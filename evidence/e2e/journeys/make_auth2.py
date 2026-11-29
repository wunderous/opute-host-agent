#!/usr/bin/env python3
"""Write the operator-audit journey (m40, gate e2e-auth-2) as JSON.

  python3 evidence/e2e/journeys/make_auth2.py

D58: each operator decision (`oauth approve`, `deny`, `revoke-consent`,
`revoke-client`, `rotate-secret`) is recorded in `authz.sqlite` and logged by the
agent, with `source=operator`, before its next request or at its next start.
auth.issuance (m37) recorded that these lines reached only the operator's
stderr; its journey and authprobe.py stay as gate e2e-auth pinned them, and
authprobe2.py adds the operator command, the outbox and the operator lines.

- auth2.operator: on one agent, every operator decision while it runs, and one
  while it is stopped; the journal holds each once and the outbox ends empty.
"""
from __future__ import annotations

import json
import os

import make_auth as m37
import make_e2e1 as base
from make_e2e1 import HERE, a, inp, req

GATE = "e2e-auth-2"
# The m40 candidate: 0.5.7 with the operator audit (D58).
CANDIDATE = os.environ.get("E2E_AUTH2_CANDIDATE", "${PARITY}/e2e/release/rust-0.5.8-rc1")
VERSION = os.environ.get("E2E_AUTH2_VERSION", "0.5.8")
OSPEC = m37.OSPEC
REL, BIN, ROOT, WORK = m37.REL, m37.BIN, m37.ROOT, m37.WORK
AP2 = "python3 /opt/opute-e2e/guest/authprobe2.py"
AGENT = (f"the {VERSION} candidate's release binary, started by the journey as a transient unit with explicit "
         "settings and its own state")
FILES = {**base.TOOL_FILES, "authprobe": inp("${REPO}/evidence/e2e/guest-tools/authprobe.py"),
         "authprobe2": inp("${REPO}/evidence/e2e/guest-tools/authprobe2.py"),
         "candidate": inp(CANDIDATE + "/host-agent-linux-x64.gz")}
SETUP = base.TOOL_STEPS + [
    {"id": "probeCopy", "copy": "authprobe", "to": "/opt/opute-e2e/guest/authprobe.py"},
    {"id": "probe2Copy", "copy": "authprobe2", "to": "/opt/opute-e2e/guest/authprobe2.py"},
    {"id": "copyCandidate", "copy": "candidate", "to": f"{REL}/host-agent-linux-x64.gz"},
    {"id": "unpack", "guest": f"gzip -dc {REL}/host-agent-linux-x64.gz > {BIN} && chmod 0755 {BIN} && "
                              f"{BIN} --version"},
]


def operator() -> dict:
    name, port = "operator", 3081
    st, clients = m37.state(name), "ci,ops:mutate"
    env = {"MCP_AUTH_TOKEN": "${SECRET:auth}", "OPUTE_OAUTH_CLIENTS": clients}
    authz = lambda mode: m37.probe(f"authz{mode.title()}", (f"authz {mode} --port {port} --binary {BIN} "  # noqa: E731
                                                             f"--state {st} --clients {clients} --token boot"))
    op = lambda id_, args: {"id": id_, "guest": f"{AP2} op --binary {BIN} --state {st} --clients {clients} {args}"}  # noqa: E731
    outbox = lambda id_: {"id": id_, "guest": f"{AP2} outbox --state {st}"}  # noqa: E731
    steps = SETUP + [
        m37.start("agent", name, port, env),
        m37.keep("keepBoot", "token:boot", "${SECRET:auth}"),
        outbox("outboxStart"),
        # while the agent runs: each decision is logged before the next request
        authz("approve"),
        outbox("outboxApprove"),
        authz("deny"),
        authz("consent"),
        m37.probe("ops", f"mint --port {port} --state {st} --client ops --cred {st}/credentials/ops.json --save ops"),
        m37.probe("rotate", f"rotate --port {port} --binary {BIN} --state {st} --client ops --token ops "
                            f"--clients {clients}"),
        op("revokeCi", "revoke-client ci"),
        outbox("outboxRecorded"),
        m37.probe("request", f"use --port {port} --token boot"),
        outbox("outboxLogged"),
        # while the agent is stopped: the decision is logged at its next start
        m37.stop("stop", name),
        op("revokeOps", "revoke-client ops"),
        outbox("outboxStopped"),
        m37.start("restart", name, port, env),
        outbox("outboxRestart"),
        {"id": "audit", "guest": f"{AP2} audit --unit e2e-agent-{name}.service"},
    ]
    every = {"approve": 2, "deny": 2, "revoke-consent": 1, "rotate-secret": 1, "revoke-client": 2}
    reqs = [
        req(OSPEC, "Issuance is audited without secrets",
            a("unpack", "stdout", equals=VERSION + "\n"), a("agent", "json.health.agentId", equals=f"e2e-{name}"),
            a("outboxStart", "json.table", equals=True), a("outboxStart", "json.rows", equals=0),
            a("authzApprove", "json.approve.exit", equals=0), a("authzApprove", "json.redirectStatus", equals=302),
            a("authzApprove", "json.approve.stderr", matches="^time=.* msg=oauth event=approve client_id="
                                                             "host-agent-bootstrap .*decided_by=cli$"),
            a("outboxApprove", "json.rows", equals=0),
            a("authzDeny", "json.deny.exit", equals=0), a("authzDeny", "json.lateApprove.exit", equals=1),
            a("authzConsent", "json.approveExit", equals=0), a("authzConsent", "json.revoke.exit", equals=0),
            a("authzConsent", "json.cleanupDeny", equals=0),
            a("ops", "json.issued", equals=True),
            a("rotate", "json.exit", equals=0), a("rotate", "json.oldToken", equals=401),
            a("rotate", "json.stderr", matches="msg=oauth event=rotate-secret client_id=ops "),
            a("revokeCi", "json.exit", equals=0),
            a("revokeCi", "json.stderr", matches="msg=oauth event=revoke-client client_id=ci "),
            a("outboxRecorded", "json.events", equals=["revoke-client"]),
            a("request", "json.status", equals=200),
            a("outboxLogged", "json.rows", equals=0),
            a("audit", "json.operator", equals=every), a("audit", "json.unmarkedDecisions", equals=0),
            a("audit", "json.recordedAtNumeric", equals=True),
            a("audit", "json.operatorLines", contains={"event": "approve", "client_id": "host-agent-bootstrap",
                                                       "resource": f"http://127.0.0.1:{port}/mcp", "scope": "read",
                                                       "decided_by": "cli", "source": "operator"}),
            a("audit", "json.operatorLines", contains={"event": "revoke-client", "client_id": "ci",
                                                       "revoked_tokens": "0", "source": "operator"}),
            scenario="Operator decision reaches the agent's log: approve, deny, a remembered consent and its "
                     "revocation, rotate-secret and revoke-client while the agent runs. Each is recorded, gone from "
                     "the store after the agent's next request, and in its journal once with source=operator; the "
                     "refused late approval records nothing"),
        req(OSPEC, "Issuance is audited without secrets",
            a("stop", "exit", equals=0), a("revokeOps", "json.exit", equals=0),
            a("revokeOps", "json.text", equals="revoked 1 token(s)"),
            a("outboxStopped", "json.events", equals=["revoke-client"]),
            a("restart", "json.health.agentId", equals=f"e2e-{name}"),
            a("outboxRestart", "json.rows", equals=0),
            a("audit", "json.operatorLines", contains={"event": "revoke-client", "client_id": "ops",
                                                       "revoked_tokens": "1", "source": "operator"}),
            scenario="Decision while the agent is stopped: revoke-client ops with the agent stopped (revoking the "
                     "token minted with the rotated secret) is recorded, and the restarted agent logs it once with "
                     "source=operator"),
        req(OSPEC, "Issuance is audited without secrets",
            a("audit", "json.markerKinds", equals=["code", "secret", "token", "verifier"]),
            a("audit", "json.hits", equals={}),
            scenario="Audit line content: none of the secrets, tokens, codes or verifiers the journey handled is in "
                     "the journal, raw or base64"),
    ]
    return base.journey(
        "auth2.operator",
        f"The operator's OAuth decisions in the agent's journal (D58) on the {VERSION} candidate: every operator "
        "command while the agent runs and one while it is stopped, the store's operator_audit rows before and after "
        "the agent logs them, and the journal searched for every value.",
        {"agent": AGENT, "files": FILES}, reqs, steps,
        m37.clean(name, more="rm -f /opt/opute-e2e/guest/authprobe2.py; "),
        allow=m37.EFFECTS + m37.agent_effects(name) + [f"sockets/tcp 127.0.0.1:{port} opute-host-agen"],
        minutes=8, gate=GATE)


JOURNEYS = [operator]


def render() -> dict[str, str]:
    return {f"{j['id']}.json": json.dumps(j, indent=1) + "\n" for j in (make() for make in JOURNEYS)}


if __name__ == "__main__":
    for name, text in render().items():
        (HERE / name).write_text(text)
        print(name)
