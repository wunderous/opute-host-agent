#!/usr/bin/env python3
"""Write the auth journeys (m37, gate e2e-auth) as JSON.

  python3 evidence/e2e/journeys/make_auth.py

The dev VM runs the release candidate. Each journey copies the candidate's
release binary in and starts its own agents from it under /tmp/e2e-agents.
`authprobe.py` acts as a client and as the operator: it keeps every secret,
token, code and verifier it handles in /root/e2e-auth (0700) and prints only
statuses, error codes, counts and modes, so the journal scan at the end can
look for each value.

- auth.issuance: the issuance contract (`oauth-issuance`) as a client and an
  operator meet it on one agent with two machine clients.
- auth.migration: a Go v0.2.4 install's store, with a live token, started
  under the candidate twice.
- auth.secrets: the relay token at each D24 path, and the public-MCP
  connector's self-probe with and without a configured client.

The scenarios a journey cannot set up on purpose are named Rust tests (see
evidence/m37/README.md): the tunnel's forwarded headers, a shared address
under backoff, a request past its expiry and the metadata fetch's pinned
address. The Cloudflare provider's connectors need the Cloudflare API, a
shared runtime, so their token file is proven by the provider's tests.
"""
from __future__ import annotations

import json
import os

import make_e2e1 as base
from make_e2e1 import HERE, T, a, inp, ok, req

GATE = "e2e-auth"
# The m37 candidate: 0.5.6 with the revocation audit fix (G1).
CANDIDATE = os.environ.get("E2E_AUTH_CANDIDATE", "${PARITY}/e2e/release/rust-0.5.7-rc1")
VERSION = os.environ.get("E2E_AUTH_VERSION", "0.5.7")
OSPEC = "openspec/specs/oauth-issuance/spec.md"
PSPEC = "openspec/specs/self-probe-in-process-token/spec.md"
RSPEC = "openspec/specs/write-only-relay-token/spec.md"
REL = "/opt/opute-e2e/releases/rust-candidate"
BIN = f"{REL}/opute-host-agent"
GO_BIN = "/opt/opute-e2e/releases/go-bin/opute-host-agent"
ROOT = "/tmp/e2e-agents"
WORK = "/root/e2e-auth"
AP = "python3 /opt/opute-e2e/guest/authprobe.py"
SW = "python3 /opt/opute-e2e/guest/secretsweep.py"
SWEEP = "/root/e2e-sweep"
TASKS_META = {"io.modelcontextprotocol/clientCapabilities": {"extensions": {"io.modelcontextprotocol/tasks": {}},
                                                             "roots": {}}}
AGENT = (f"the {VERSION} candidate's release binary, started by the journey as transient units with explicit "
         "settings and their own state")
FILES = {**base.TOOL_FILES, "authprobe": inp("${REPO}/evidence/e2e/guest-tools/authprobe.py"),
         "candidate": inp(CANDIDATE + "/host-agent-linux-x64.gz")}
SETUP = base.TOOL_STEPS + [
    {"id": "probeCopy", "copy": "authprobe", "to": "/opt/opute-e2e/guest/authprobe.py"},
    {"id": "copyCandidate", "copy": "candidate", "to": f"{REL}/host-agent-linux-x64.gz"},
    {"id": "unpack", "guest": f"gzip -dc {REL}/host-agent-linux-x64.gz > {BIN} && chmod 0755 {BIN} && "
                              f"{BIN} --version"},
]
EFFECTS = [f"files/{REL}*", f"files/{WORK}*", f"files/{ROOT}"]


def state(name: str) -> str:
    return f"{ROOT}/{name}/state"


def start(id_: str, name: str, port: int, env: dict, binary: str = BIN) -> dict:
    """An agent as transient unit e2e-agent-NAME with its own state; prints its health."""
    envs = " ".join(f"--env '{k}={v}'" for k, v in env.items())
    return {"id": id_, "guest": f"{T} agent start {name} --port {port} --id e2e-{name} --binary {binary} {envs}"}


def stop(id_: str, name: str) -> dict:
    return {"id": id_, "guest": f"{T} agent stop {name}"}


def keep(id_: str, name: str, value: str) -> dict:
    return {"id": id_, "guest": f"{AP} keep {name} <<'EOF'\n{value}\nEOF"}


def probe(id_: str, args: str, confirms: list[str] | None = None) -> dict:
    step = {"id": id_, "guest": f"{AP} {args}"}
    if confirms:
        step["confirms"] = confirms
    return step


def agent_effects(*names: str) -> list[str]:
    return [*(f"files/{ROOT}/{n}*" for n in names),
            *(f"processes//system.slice/e2e-agent-{n}.service opute-host-agen" for n in names),
            *(f"system/{kind}/e2e-agent-{n}.service" for n in names for kind in ("units", "unitFiles"))]


def clean(*names: str, more: str = "") -> list[dict]:
    removes = "".join(f"{T} agent remove {n} >/dev/null; " for n in names)
    return [{"id": "clean", "guest": f"{removes}{more}rm -rf {REL} {WORK} /opt/opute-e2e/guest/authprobe.py; "
                                     f"rmdir {ROOT} 2>/dev/null; true"}]


def journey(id_, description, requirements, steps, cleanup, allow=(), minutes=20, files=FILES, **inputs):
    return base.journey(id_, description, {"agent": AGENT, **inputs, "files": files}, requirements, steps, cleanup,
                        allow=EFFECTS + list(allow), minutes=minutes, gate=GATE)


# --- auth.issuance -------------------------------------------------------------------------------

def issuance() -> dict:
    port, st = 3071, state("auth")
    cred = lambda c: f"{st}/credentials/{c}.json"  # noqa: E731
    env = {"MCP_AUTH_TOKEN": "${SECRET:auth}", "OPUTE_OAUTH_CLIENTS": "ci,ops:mutate"}
    mint = lambda id_, args: probe(id_, f"mint --port {port} --state {st} {args}")  # noqa: E731
    authz = lambda mode: probe(f"authz{mode.title()}", (f"authz {mode} --port {port} --binary {BIN} "  # noqa: E731
                                                         f"--state {st} --clients ci,ops:mutate --token boot"))
    tunnel = "--host e2e-auth.example --https"
    steps = SETUP + [
        start("agent", "auth", port, env),
        keep("keepBoot", "token:boot", "${SECRET:auth}"),
        probe("files", f"files --state {st}"),
        # successes first: five failing grants put loopback under backoff
        mint("ci", f"--client ci --cred {cred('ci')} --save ci"),
        probe("ciUse", f"use --port {port} --token ci"),
        mint("tunnel", f"--client ci --cred {cred('ci')} --basic {tunnel} --save tunnel"),
        probe("tunnelUse", f"use --port {port} --token tunnel {tunnel}"),
        probe("tunnelLoopback", f"use --port {port} --token tunnel"),
        mint("unrelated", f"--client ci --cred {cred('ci')} --resource https://unrelated.example/mcp"),
        mint("noSecret", "--client ci --no-secret"),
        mint("wrongSecret", "--client ci --wrong"),
        mint("public", "--client host-agent-bootstrap --wrong"),
        mint("providerPublic", f"--client host-agent-provider --no-secret {tunnel}"),
        # the backoff window (60 s) passes before the operator's flows
        {"id": "window", "guest": "sleep 62; echo waited"},
        authz("approve"),
        authz("deny"),
        authz("http"),
        authz("consent"),
        authz("prefix"),
        authz("flood"),
        mint("ops", f"--client ops --cred {cred('ops')} --save ops"),
        probe("rotate", f"rotate --port {port} --binary {BIN} --state {st} --client ops --token ops "
                        "--clients ci,ops:mutate"),
        probe("revoke", f"revoke --port {port} --token ci"),
        {"id": "window2", "guest": "sleep 62; echo waited"},
        probe("backoff", f"backoff --port {port} --client ops --cred {cred('ops')}"),
        mint("ciAgain", f"--client ci --cred {cred('ci')} --save ciAgain"),
        # a restart without ci
        stop("stop", "auth"),
        start("restart", "auth", port, {**env, "OPUTE_OAUTH_CLIENTS": "ops:mutate"}),
        probe("gone", f"gone --port {port} --state {st} --client ci --token ciAgain"),
        probe("audit", "audit --unit e2e-agent-auth.service"),
    ]
    denied = lambda s, status, error: [a(s, "json.status", equals=status), a(s, "json.error", equals=error),  # noqa: E731
                                       a(s, "json.issued", equals=False), a(s, "json.rowsAdded", equals=0)]
    issued = lambda s: [a(s, "json.status", equals=200), a(s, "json.issued", equals=True),  # noqa: E731
                        a(s, "json.rowsAdded", equals=1)]
    mode = {"mode": "0o600", "owner": "opute"}
    reqs = [
        req(OSPEC, "Every issued token is backed by a credential or an operator approval",
            a("unpack", "stdout", equals=VERSION + "\n"), a("agent", "json.health.agentId", equals="e2e-auth"),
            *denied("noSecret", 401, "invalid_client"), *denied("wrongSecret", 401, "invalid_client"),
            *denied("public", 400, "unauthorized_client"),
            a("authzHttp", "json.pollHasCode", equals=False), a("authzHttp", "json.stillPending", equals=True),
            scenario="client_credentials without a secret or with a wrong one is 401 invalid_client and writes no "
                     "token row; the bootstrap client cannot use client_credentials (400 unauthorized_client); an "
                     "unapproved authorization request hands out no code"),
        req(OSPEC, "Provisioned credentials for machine clients",
            a("files", "json.dir", equals={"mode": "0o700", "owner": "opute"}),
            a("files", "json.files", equals={"ci.json": mode, "host-agent-provider.json": mode, "ops.json": mode}),
            *[a("files", f"json.clients.{c}", equals={"confidential": True, "hash": True, "matches": True})
              for c in ("ci", "host-agent-provider", "ops")],
            a("files", "json.plaintextInStore", equals=[]),
            scenario="First start provisions credentials: 0600 files in a 0700 directory owned by the agent's user, "
                     "and the store holds only their hashes"),
        req(OSPEC, "Provisioned credentials for machine clients",
            a("restart", "json.health.agentId", equals="e2e-auth"),
            a("gone", "json.credentialFile", equals=False), a("gone", "json.row", equals=0),
            a("gone", "json.liveTokens", equals=0), a("gone", "json.token", equals=401),
            scenario="A client is no longer listed: after a restart without ci its tokens are revoked, its row is "
                     "deleted and credentials/ci.json is gone"),
        req(OSPEC, "Provisioned credentials for machine clients",
            a("rotate", "json.exit", equals=0), a("rotate", "json.fileChanged", equals=True),
            a("rotate", "json.file", equals=mode), a("rotate", "json.oldSecret", equals=401),
            a("rotate", "json.oldSecretError", equals="invalid_client"), a("rotate", "json.oldToken", equals=401),
            a("rotate", "json.newSecret", equals=200), a("rotate", "json.newToken", equals=200),
            scenario="Rotation revokes outstanding tokens: `oauth rotate-secret ops` writes a new secret file, the "
                     "old secret stops working and the client's token is revoked"),
        req(OSPEC, "Provider access paths",
            *denied("providerPublic", 401, "invalid_client"),
            scenario="Provider without the credential: a token request for host-agent-provider through the public "
                     "host without client authentication is 401 invalid_client and writes no token"),
        req(OSPEC, "Operator approval of interactive authorization requests",
            a("authzApprove", "json.pageStatus", equals=200), a("authzApprove", "json.rowStatus", equals="pending"),
            a("authzApprove", "json.approve.exit", equals=0),
            a("authzApprove", "json.approve.text", matches="^approved USERCODE for host-agent-bootstrap on "),
            a("authzApprove", "json.redirectStatus", equals=302), a("authzApprove", "json.hasCode", equals=True),
            a("authzApprove", "json.iss", equals=f"http://127.0.0.1:{port}"),
            a("authzApprove", "json.state", equals="e2e-approve"),
            a("authzApprove", "json.secondPoll.hasCode", equals=False),
            a("authzApprove", "json.redeem.status", equals=200),
            a("authzApprove", "json.redeem.resource", equals=f"http://127.0.0.1:{port}/mcp"),
            a("authzApprove", "json.reuse.error", equals="invalid_grant"),
            scenario="Operator approves from the CLI (the bootstrap client, a registered public client; a CIMD "
                     "client's fetch is the named test): the waiting page redirects once with a code, iss and state, "
                     "and the code redeems once with its PKCE verifier for the requested resource"),
        req(OSPEC, "Operator approval of interactive authorization requests",
            a("authzDeny", "json.deny.exit", equals=0), a("authzDeny", "json.redirectStatus", equals=302),
            a("authzDeny", "json.error", equals="access_denied"), a("authzDeny", "json.hasCode", equals=False),
            a("authzDeny", "json.codesAdded", equals=0), a("authzDeny", "json.rowStatus", equals="denied"),
            a("authzDeny", "json.lateApprove.exit", equals=1),
            a("authzDeny", "json.lateApprove.stderr", equals="authorization request USERCODE is denied"),
            scenario="Operator denies: the client is redirected with error=access_denied and no code exists"),
        req(OSPEC, "Operator approval of interactive authorization requests",
            a("authzHttp", "json.stillPending", equals=True), a("authzHttp", "json.pollAfter", equals=200),
            a("authzHttp", "json.oauthTools", equals=[]), a("authzHttp", "json.cleanupDeny", equals=0),
            a("authzApprove", "json.control", equals=False), a("authzApprove", "json.names", equals=True),
            a("authzApprove", "json.frameOptions", equals="DENY"),
            a("authzApprove", "json.cacheControl", equals="no-store"),
            a("authzApprove", "json.csp", matches="frame-ancestors 'none'"),
            scenario="Approval is not reachable over HTTP: twelve attempts (four routes and methods, with and "
                     "without the bearer) leave the request pending; no tool names oauth; the page has no control "
                     "and forbids framing and caching"),
        req(OSPEC, "Operator approval of interactive authorization requests",
            a("authzConsent", "json.approveExit", equals=0), a("authzConsent", "json.first.status", equals=200),
            a("authzConsent", "json.secondStatus", equals=302), a("authzConsent", "json.secondHasCode", equals=True),
            a("authzConsent", "json.second.status", equals=200), a("authzConsent", "json.pendingAdded", equals=0),
            a("authzConsent", "json.consentListed", equals=True),
            a("authzConsent", "json.revoke.exit", equals=0),
            a("authzConsent", "json.tokensAfterRevoke", equals={"consent1": 401, "consent2": 401}),
            a("authzConsent", "json.thirdStatus", equals=200), a("authzConsent", "json.thirdPending", equals=True),
            scenario="Remembered consent: the next authorization gets a code without a pending step; revoking the "
                     "consent revokes both tokens and the next authorization waits again"),
        req(OSPEC, "Issued tokens name only resources this agent serves",
            *denied("unrelated", 400, "invalid_target"),
            *issued("ci"), a("ci", "json.resource", equals=f"http://127.0.0.1:{port}/mcp"),
            a("ciUse", "json.status", equals=200),
            *issued("tunnel"), a("tunnel", "json.resource", equals="https://e2e-auth.example/mcp"),
            a("tunnelUse", "json.status", equals=200), a("tunnelLoopback", "json.status", equals=403),
            scenario="Minting for an arbitrary host is 400 invalid_target; a token minted with a tunnel's Host and "
                     "X-Forwarded-Proto names https://e2e-auth.example/mcp and serves only there"),
        req(OSPEC, "Redirect, client metadata and abuse hardening",
            a("authzPrefix", "json.status", equals=400), a("authzPrefix", "json.body", equals="invalid redirect_uri"),
            a("authzPrefix", "json.pendingAdded", equals=0),
            scenario="Redirect prefix trick: http://127.0.0.1.attacker.example/callback is refused and records "
                     "nothing"),
        req(OSPEC, "Redirect, client metadata and abuse hardening",
            a("authzFlood", "json.opened", equals=[200, 200, 200]), a("authzFlood", "json.pendingBefore", equals=3),
            a("authzFlood", "json.fourthStatus", equals=302),
            a("authzFlood", "json.fourthError", equals="temporarily_unavailable"),
            a("authzFlood", "json.rowsAdded", equals=0), a("authzFlood", "json.cleanupDeny", equals=[0, 0, 0]),
            scenario="Pending request flood: with three pending requests the client's fourth is "
                     "temporarily_unavailable and creates no row"),
        req(OSPEC, "Redirect, client metadata and abuse hardening",
            a("backoff", "json.failing", equals=[401, 401, 401, 401, 401]), a("backoff", "json.valid", equals=200),
            a("backoff", "json.validIssued", equals=True), a("backoff", "json.after", equals=429),
            a("backoff", "json.afterError", equals="slow_down"),
            scenario="Failures from a shared address do not lock out a valid client: after five failures from "
                     "loopback a valid secret is served, and the next failing request is 429 slow_down"),
        req(OSPEC, "Issuance is audited without secrets",
            a("revoke", "json.status", equals=200), a("revoke", "json.after", equals=401),
            a("audit", "json.events.issue", gte=6), a("audit", "json.events.deny", gte=5),
            a("audit", "json.events.revoke", equals=1), a("audit", "json.events.provision", equals=3),
            a("audit", "json.events.deprovision", equals=1), a("audit", "json.events.approve", equals=1),
            a("audit", "json.lines", contains={"event": "issue", "client_id": "ci", "grant": "client_credentials",
                                               "resource": f"http://127.0.0.1:{port}/mcp", "outcome": "issued",
                                               "remote": "127.0.0.1", "scope": "read"}),
            a("audit", "json.lines", contains={"event": "revoke", "client_id": "ci",
                                               "resource": f"http://127.0.0.1:{port}/mcp", "outcome": "revoked",
                                               "remote": "127.0.0.1"}),
            a("audit", "json.markerKinds", equals=["code", "secret", "token", "verifier"]),
            a("audit", "json.hits", equals={}),
            scenario="Audit line content: the journal has a line per issuance, denial, revocation, provisioning "
                     "and consent approval with client, grant, resource, outcome and address; none of the secrets, "
                     "tokens, codes or verifiers the journey handled is in it, raw or base64"),
        req(OSPEC, "Issuance is audited without secrets",
            a("authzApprove", "json.approve.stderr", matches="^time=.* msg=oauth event=approve client_id="
                                                             "host-agent-bootstrap .*decided_by=cli$"),
            a("rotate", "json.stderr", matches="msg=oauth event=rotate-secret client_id=ops "),
            scenario="An operator's decision and rotation are logged by the oauth command, to its own stderr "
                     "(owner question Q-M37-1: they are not in the agent's journal)"),
    ]
    return journey(
        "auth.issuance",
        f"OAuth issuance (oauth-issuance) on the {VERSION} candidate, as a client and an operator meet it: "
        "provisioned credentials, client_credentials refusals, a tunnel's audience, the operator's approval, denial "
        "and remembered consent through the oauth command, HTTP attempts to decide, the redirect and flood limits, "
        "rotation, revocation, backoff, a client dropped at restart, and the journal searched for every value.",
        reqs, steps, clean("auth"), allow=agent_effects("auth") + [f"sockets/tcp 127.0.0.1:{port} opute-host-agen"],
        minutes=12)


# --- auth.migration ------------------------------------------------------------------------------

def migration() -> dict:
    port, st = 3072, state("mig")
    go_env = {"MCP_AUTH_TOKEN": "${SECRET:mig}", "OPUTE_HOST_OAUTH_CLIENT_SECRET": "${SECRET:migClient}"}
    rust_env = {"MCP_AUTH_TOKEN": "${SECRET:mig}", "OPUTE_OAUTH_CLIENTS": "ci"}
    files = {**FILES, "go": inp("${PARITY}/releases/go-published-v0.2.4/host-agent-linux-x64.gz")}
    steps = SETUP + [
        {"id": "goCopy", "copy": "go", "to": "/opt/opute-e2e/releases/go-bin/host-agent-linux-x64.gz"},
        {"id": "goUnpack", "guest": f"gzip -dc /opt/opute-e2e/releases/go-bin/host-agent-linux-x64.gz > {GO_BIN} && "
                                    f"chmod 0755 {GO_BIN} && {GO_BIN} --version"},
        start("go", "mig", port, go_env, binary=GO_BIN),
        keep("keepClient", "secret:migClient", "${SECRET:migClient}"),
        keep("keepBoot", "token:boot", "${SECRET:mig}"),
        probe("goMint", f"mint --port {port} --state {st} --client opute-mcp-host --secret secret:migClient "
                        "--save go"),
        probe("goUse", f"use --port {port} --token go"),
        stop("goStop", "mig"),
        probe("goSchema", f"schema --state {st}"),
        start("rust", "mig", port, rust_env),
        probe("rustGoToken", f"use --port {port} --token go"),
        probe("rustBoot", f"use --port {port} --token boot"),
        probe("rustSchema", f"schema --state {st}"),
        stop("rustStop", "mig"),
        start("again", "mig", port, rust_env),
        probe("againSchema", f"schema --state {st}"),
        probe("againBoot", f"use --port {port} --token boot"),
        probe("audit", "audit --unit e2e-agent-mig.service"),
    ]
    go_tables = {"clients": ["client_id", "secret_hash", "client_type", "redirect_uris", "metadata_url",
                             "confidential", "created_at"],
                 "codes": ["code", "client_id", "resource", "code_challenge", "redirect_uri", "expires_at", "used"],
                 "tokens": ["token_hash", "client_id", "resource", "scope", "expires_at", "revoked", "created_at"]}
    reqs = [
        req(OSPEC, "Migration revokes pre-existing tokens",
            a("goUnpack", "stdout", equals="0.2.4\n"), a("go", "json.health.agentId", equals="e2e-mig"),
            a("goMint", "json.issued", equals=True), a("goUse", "json.status", equals=200),
            a("goSchema", "json.live", equals=1),
            a("rust", "json.health.agentId", equals="e2e-mig"),
            a("rustGoToken", "json.status", equals=401), a("rustBoot", "json.status", equals=200),
            a("rustSchema", "json.revoked", equals=1), a("rustSchema", "json.live", equals=0),
            a("rustSchema", "json.tables.tokens.rows", equals=1),
            *[a("rustSchema", f"json.tables.{t}.columns[{i}]", equals=c)
              for t, cols in go_tables.items() for i, c in enumerate(cols)],
            a("rustSchema", "json.migrations", equals=["oauth-issuance.v1", "oauth-scopes.v1"]),
            scenario="Upgrade with live tokens: a token Go issued is refused with 401 after the first start, the "
                     "bootstrap bearer keeps working, and Go's tables keep their columns and rows"),
        req(OSPEC, "Migration revokes pre-existing tokens",
            a("again", "json.health.agentId", equals="e2e-mig"), a("againBoot", "json.status", equals=200),
            a("againSchema", "json.revoked", equals=1),
            a("againSchema", "json.migrations", equals=["oauth-issuance.v1", "oauth-scopes.v1"]),
            a("audit", "json.events.migrate", equals=1),
            a("audit", "json.lines", contains={"event": "migrate", "migration": "oauth-issuance.v1",
                                               "revoked_tokens": "1"}),
            a("audit", "json.hits", equals={}),
            scenario="Idempotent migration: the second start revokes nothing and regenerates no credential"),
    ]
    # the credential files the first start wrote are the ones the second start keeps
    reqs[1]["pass"].append(a("againSchema", "json.credentials",
                             equalsStep={"step": "rustSchema", "path": "json.credentials"}))
    return journey(
        "auth.migration",
        f"OAuth issuance's migration on the {VERSION} candidate: the published Go v0.2.4 release issues a token "
        "on its own store, the candidate starts on that store twice, and the store, the token and the journal are "
        "read after each start. Go is the source install, not an oracle.",
        reqs, steps, clean("mig", more="rm -rf /opt/opute-e2e/releases/go-bin; "), files=files,
        allow=agent_effects("mig") + ["files//opt/opute-e2e/releases/go-bin*",
                                      f"sockets/tcp 127.0.0.1:{port} opute-host-agen"],
        minutes=8, go=f"{base.GO_REL} (published Go v0.2.4 release, SHA256SUMS pinned)")


# --- auth.secrets --------------------------------------------------------------------------------

TUNNEL_UNITS = "/etc/systemd/system/opute-cloudflared-*.service"


def tunnel_task(id_: str, binding: str, port: int, target: dict) -> list[dict]:
    args = {"bindingId": binding, "endpoint": f"https://{binding}.invalid/mcp", "scope": "system",
            "localTarget": f"http://127.0.0.1:{port}/mcp", "tunnelToken": "${SECRET:tunnelToken}"}
    return [base.call(id_ + "Call", "ensure_public_mcp_tunnel", args, meta=TASKS_META, **target,
                      capture={"TID_" + id_: "response.body.result.taskId"}),
            {"id": id_, "mcp": "tasks/get", "params": {"taskId": "${TID_" + id_ + "}"}, "meta": TASKS_META, **target,
             "until": {"path": "response.body.result.status", "in": ["completed", "failed", "cancelled"]},
             "timeout": 300, "interval": 3}]


def secrets() -> dict:
    canary = "${SECRET:relayToken}"
    plain, client = ("plain", 3075), ("probe", 3076)
    on = lambda n, p: {"port": p, "auth": f"secret:{n}"}  # noqa: E731
    o = on(*plain)
    markers = f"{SWEEP}/markers.json"
    plant = lambda n, extra: (f"{SW} plant --env {SWEEP}/{n}.env --markers {markers} "  # noqa: E731
                              f"--set MCP_AUTH_TOKEN=${{SECRET:{n}}} --setting OPUTE_REMOTE_AGENT_ID=e2e-{n} {extra}"
                              "--marker relayToken=" + canary + " --marker tunnelToken=${SECRET:tunnelToken}")
    service = {"uri": "cluster:local:e2e-auth", "databases": ["e2e"], "consumerSecretName": "e2e-db",
               "consumerSecretLabel": "e2e", "serviceOwner": "e2e", "servicePartOf": "e2e",
               "consumerDatabaseKeys": {"e2e": "DATABASE_URL"},
               "localRelay": {"sessionId": "e2e-auth", "relayToken": canary, "listenHost": "127.0.0.1",
                              "listenPort": 3079, "targetHost": "127.0.0.1", "targetPort": 5432}}
    unbound = lambda tool: (f'Error: resolve {tool} argument "uri": adopt cluster cluster:local:e2e-auth: '  # noqa: E731
                            "no active Kubernetes provider is installed")
    pg_task = lambda id_, tool, args: [  # noqa: E731
        base.call(id_ + "Call", tool, args, meta=TASKS_META, **o, capture={"TID_" + id_: "response.body.result.taskId"}),
        {"id": id_, "mcp": "tasks/get", "params": {"taskId": "${TID_" + id_ + "}"}, "meta": TASKS_META, **o,
         "until": {"path": "response.body.result.status", "in": ["completed", "failed", "cancelled"]},
         "timeout": 120, "interval": 2}]
    scan = (f"{SW} scan --markers {markers} --unit e2e-sweep-plain.service --state {ROOT} "
            f"--holder {ROOT}/plain/state/credentials/host-agent-provider.json "
            f"--holder {ROOT}/probe/state/credentials/host-agent-provider.json "
            f"--holder {ROOT}/probe/state/credentials/probe.json "
            + " ".join(f"--root {r}" for r in ("/etc", "/opt", "/tmp", "/var/tmp", "/home", "/root", "/run",
                                               "/usr/local", "/srv")))
    steps = SETUP + [
        {"id": "sweepTool", "copy": "secretsweep", "to": "/opt/opute-e2e/guest/secretsweep.py"},
        {"id": "plantPlain", "guest": plant("plain", "")},
        {"id": "plantProbe", "guest": plant("probe", "--setting OPUTE_OAUTH_CLIENTS=probe ")},
        {"id": "plainAgent", "guest": f"{SW} agent start plain --port {plain[1]} --env {SWEEP}/plain.env "
                                      f"--binary {BIN} --allow-mutations"},
        {"id": "probeAgent", "guest": f"{SW} agent start probe --port {client[1]} --env {SWEEP}/probe.env "
                                      f"--binary {BIN} --allow-mutations"},
        {"id": "markProvider", "guest": f"{SW} mark --credential {ROOT}/plain/state/credentials/host-agent-provider.json "
                                        f"--as plainProvider --markers {markers}"},
        {"id": "markProbe", "guest": f"{SW} mark --credential {ROOT}/probe/state/credentials/probe.json "
                                     f"--as probeClient --markers {markers}"},
        keep("keepBoot", "token:plain", "${SECRET:plain}"),
        base.mcp("list", "tools/list", **o),
        probe("writeOnly", f"writeonly --port {plain[1]} --token plain"),
        base.call("release", "release_postgresql_service_relay", {"sessionId": "e2e-auth", "relayToken": canary}, **o),
        {"id": "noRelay", "guest": "ss -ltnH 'sport = :3079' | wc -l", "confirms": ["release"]},
        base.call("status", "get_postgresql_service_status", service, **o),
        *pg_task("reconcile", "reconcile_postgresql_service", service),
        *pg_task("remove", "remove_postgresql_service", {**service, "confirm": True}),
        *tunnel_task("plainTunnel", "e2e-auth-plain", plain[1], o),
        {"id": "plainUnit", "guest": "systemctl is-enabled opute-cloudflared-e2e-auth-plain.service",
         "confirms": ["plainTunnel"]},
        base.mcp("probeList", "tools/list", **on(*client)),
        *tunnel_task("probeTunnel", "e2e-auth-probe", client[1], on(*client)),
        probe("probeAudit", "audit --unit e2e-sweep-probe.service"),
        probe("plainAudit", "audit --unit e2e-sweep-plain.service"),
        {"id": "scan", "guest": scan},
    ]
    paths = {f"{t}/{p}": {"writeOnly": True, "type": "string", "minLength": 32}
             for t, p in (("release_postgresql_service_relay", "relayToken"),
                          ("get_postgresql_service_status", "localRelay.relayToken"),
                          ("reconcile_postgresql_service", "localRelay.relayToken"),
                          ("remove_postgresql_service", "localRelay.relayToken"))}
    responses = [a(s, "response.body", excludes="<secret:")
                 for s in ("list", "release", "status", "reconcileCall", "reconcile", "removeCall", "remove")]
    reqs = [
        req(RSPEC, "The PostgreSQL relay token is published write-only",
            a("unpack", "stdout", equals=VERSION + "\n"), ok("plainAgent"),
            a("writeOnly", "json", equals=paths),
            scenario="The catalog marks the token: each D24 path is writeOnly and keeps its type and minLength"),
        req(RSPEC, "No durable sink keeps the relay token",
            a("release", "response.body.result.isError", **{"in": [False, "<absent>"]}),
            a("release", "response.body.result.content[0].text", equals="PostgreSQL service relay was released"),
            a("release", "response.body.result.structuredContent.removed", equals=False),
            a("noRelay", "stdout", equals="0\n"),
            a("status", "response.body.result.isError", equals=True),
            a("status", "response.body.result.content[0].text", equals=unbound("get_postgresql_service_status")),
            a("reconcile", "response.body.result.status", equals="completed"),
            a("reconcile", "response.body.result.result.isError", equals=True),
            a("reconcile", "response.body.result.result.content[0].text",
              equals=unbound("reconcile_postgresql_service")),
            a("remove", "response.body.result.status", equals="completed"),
            a("remove", "response.body.result.result.isError", equals=True),
            a("remove", "response.body.result.result.content[0].text", equals=unbound("remove_postgresql_service")),
            *responses, a("scan", "json.journal", equals=[]), a("scan", "json.store", equals=[]),
            a("scan", "json.looseFiles", equals=[]),
            scenario="A canary token at each D24 path: the release finds no relay for the session, the other "
                     "calls (two of them durable tasks) end without a Kubernetes provider, and no response, journal line, store file or other file holds it"),
        req(PSPEC, "The public-MCP connector probes the agent's own resources as a configured client",
            a("plainTunnel", "response.body.result.status", equals="completed"),
            a("plainTunnel", "response.body.result.result.isError", **{"in": [False, "<absent>"]}),
            a("plainTunnel", "response.body.result.result.structuredContent.origin.authorizationMode",
              equals="unverified"),
            a("plainTunnel", "response.body.result.result.structuredContent.publicAuth.authorizationMode",
              equals="unverified"),
            a("plainUnit", "stdout", equals="enabled\n"), a("plainAudit", "json.events.issue", equals="<absent>"),
            scenario="No client configured: no probe request is sent (no token is issued), both endpoints are "
                     "reported unverified, and the call does not fail for that reason"),
        req(PSPEC, "The public-MCP connector probes the agent's own resources as a configured client",
            ok("probeAgent"), a("probeTunnel", "response.body.result.status", **{"in": ["completed", "failed"]}),
            a("probeTunnel", "response.body.result.result.isError", equals=True),
            a("probeTunnel", "response.body.result.result.content[0].text",
              matches="^Error: probe authenticated public MCP endpoint: public MCP endpoint did not become ready "
                      "within .*e2e-auth-probe\\.invalid"),
            a("probeAudit", "json.lines", contains={"event": "issue", "client_id": "probe",
                                                    "grant": "client_credentials",
                                                    "resource": f"http://127.0.0.1:{client[1]}/mcp",
                                                    "outcome": "issued", "remote": "127.0.0.1", "scope": "read"}),
            a("probeAudit", "json.hits", equals={}),
            scenario="Probing the origin: with OPUTE_OAUTH_CLIENTS=probe the origin probe's token is issued to "
                     "probe for the origin's resource; the call then fails on the unresolvable public endpoint"),
    ]
    files = {**FILES, "secretsweep": inp("${REPO}/evidence/e2e/guest-tools/secretsweep.py")}
    connector = lambda b: [f"files//etc/opute/tunnels/{b}.env",  # noqa: E731
                           f"files//etc/systemd/system/multi-user.target.wants/opute-cloudflared-{b}.service",
                           f"files//etc/systemd/system/opute-cloudflared-{b}.service",
                           f"files//opt/opute/tunnels/{b}", f"files//opt/opute/tunnels/{b}/cloudflared"]
    cleanup = [
        {"id": "removeConnectors", "guest": (
            f"for u in {TUNNEL_UNITS}; do [ -e \"$u\" ] && systemctl disable --now \"$(basename \"$u\")\"; done; "
            f"rm -f {TUNNEL_UNITS}; rm -rf /etc/opute/tunnels /opt/opute/tunnels; rmdir /opt/opute 2>/dev/null; "
            "systemctl daemon-reload; true")},
        {"id": "removeAgents", "guest": f"{SW} agent stop plain >/dev/null; {SW} agent stop probe >/dev/null; "
                                        f"rm -rf {SWEEP}; true"},
        *clean(),
    ]
    return journey(
        "auth.secrets",
        f"Auth secrets on the {VERSION} candidate: a canary relay token at each D24 path of the PostgreSQL service "
        "tools, and the public-MCP connector's self-probe on an "
        "agent with no OAuth client and on one with a client; the journal, the stores and the host's files are "
        "searched for every value.",
        reqs, steps, cleanup, files=files, minutes=15,
        allow=["files//etc/opute/tunnels", "files//opt/opute", "files//opt/opute/tunnels", f"files/{SWEEP}*",
               *connector("e2e-auth-plain"), *connector("e2e-auth-probe"),
               f"files/{ROOT}/plain*", f"files/{ROOT}/probe*",
               *(f"system/{kind}/{u}.service" for kind in ("units", "unitFiles")
                 for u in ("e2e-sweep-plain", "e2e-sweep-probe", "opute-cloudflared-e2e-auth-plain",
                           "opute-cloudflared-e2e-auth-probe")),
               "processes//system.slice/e2e-sweep-plain.service opute-host-agen",
               "processes//system.slice/e2e-sweep-probe.service opute-host-agen",
               f"sockets/tcp 127.0.0.1:{plain[1]} opute-host-agen", f"sockets/tcp 127.0.0.1:{client[1]} opute-host-agen"])


JOURNEYS = [issuance, migration, secrets]


def render() -> dict[str, str]:
    return {f"{j['id']}.json": json.dumps(j, indent=1) + "\n" for j in (make() for make in JOURNEYS)}


if __name__ == "__main__":
    for name, text in render().items():
        (HERE / name).write_text(text)
        print(name)
