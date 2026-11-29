#!/usr/bin/env python3
"""Write the one-connector journeys (m39, D57, gate e2e-connectors-2) as JSON.

  python3 evidence/e2e/journeys/make_connectors2.py

The m38 journeys (`make_connectors.py`, gate e2e-connectors) stay as their
run recorded them. These rerun every placement on the live account under
D57:

- every connector reads `--token-file` from a file only root and its user
  can read;
- each ensure that mints a tunnel writes a 0600 record holding no token, and
  returns its `connectorRef`;
- removal by that reference stops the connectors first and leaves no tunnel,
  CNAME, unit, token file or record.

`connprobe2.py` reads each connector's unit or pod and its token file, never
printing the token, and lists the provider's records. Hostnames are
e2e-c<n>-<run>.opute.io and tunnels e2e-c<n>-<run>; the site's records and
tunnels are never named.

- conn2.host: user scope (c1); system scope, refused before anything is
  minted (c2); with an endpoint (c3), migrating a planted pre-D57 env file.
- conn2.container (c4), conn2.ha (c6), conn2.kubernetes (c5).
- conn2.restart (c7): the agent and the provider restart between ensure and
  removal.
"""
from __future__ import annotations

import json
import os

import make_connectors as m38
import make_e2e1 as base
import make_e2e7 as e7
from make_e2e1 import HERE, a, inp, req
from make_e2e3a import call, direct, res, task
from make_e2e4a import OPUTE_UID

GATE = "e2e-connectors-2"
VERSION = m38.VERSION
SPEC = "openspec/specs/cloudflare-connector-token-file/spec.md"
RSPEC = "openspec/specs/cloudflare-connector-record/spec.md"
PSPEC = "openspec/specs/public-mcp-tunnel-removal/spec.md"
TOKEN_RULE = "A Cloudflare connector reads its run token from a private file"
MIGRATION = "An env-file public-MCP connector migrates on its next ensure"
RECORDED = "Every connector has a durable record"
ONE_TEARDOWN = "One teardown removes what a record names"
HA_REMOVAL = "An HA endpoint is removed by its reference"
ADMISSION = "A connector call is admitted before anything is minted"
REMOVAL = "The public-MCP connector can be removed"
CANDIDATE = os.environ.get("E2E_CONN2_CANDIDATE", "${PARITY}/e2e/release/rust-0.5.7-rc5")
CP = "python3 /opt/opute-e2e/guest/connprobe2.py"
STATE_DIR = "/home/opute/.local/state/opute"
RECORDS = f"{STATE_DIR}/providers/com.opute.cloudflare/connectors"
STATE = [*m38.STATE, STATE_DIR]
REF = "^cfc-[0-9a-f]{36}$"
CONNECTOR_REF = "response.body.result.result.structuredContent.connectorRef"
CANDIDATE_FILES = {"candidate": inp(CANDIDATE + "/host-agent-linux-x64.gz"),
                   "providerCandidate": inp(CANDIDATE + "/opute-provider-cloudflare-linux-x64")}
FILES = {**{k: v for k, v in m38.FILES.items() if k != "connprobe"}, **CANDIDATE_FILES,
         "connprobe2": inp("${REPO}/evidence/e2e/guest-tools/connprobe2.py")}
# The state observer excludes ~/.local/state, so the journeys see the records through `connprobe2.py records`
# (present while a connector is up, gone after its removal), and cleanup removes the directory.
RECORD_DIRS: list[str] = []
STATE_CLEAN = "rm -rf /home/opute/.local/state/opute; rmdir /home/opute/.local/state 2>/dev/null; "


def setup(activate: str = "") -> list[dict]:
    """m38's setup, with connprobe2.py in place of connprobe.py."""
    out = []
    for step in m38.setup(activate):
        if step["id"] == "probeCopy":
            step = {"id": "probeCopy", "copy": "connprobe2", "to": "/opt/opute-e2e/guest/connprobe2.py"}
        out.append(step)
    return out


def records(id_: str, tunnel: str, confirms: list[str]) -> dict:
    return {"id": id_, "guest": f"{CP} records --dir {RECORDS} --tunnel {tunnel}", "confirms": confirms}


def recorded(id_: str, kind: str) -> list[dict]:
    """One private record of the tunnel, of the connector kind, holding no token field."""
    return [a(id_, "json.dirMode", equals="0o700"), a(id_, "json.count", equals=1),
            a(id_, "json.records[0].mode", equals="0o600"), a(id_, "json.records[0].kind", equals=kind),
            a(id_, "json.records[0].reference", matches=REF if kind != "haGuests" else "^mesh-[0-9a-f]{36}$"),
            a(id_, "json.records[0].keys", equals=["connector", "hostnames", "reference", "tunnelName"])]


def unrecorded(id_: str) -> list[dict]:
    return [a(id_, "json.count", equals=0)]


def connector(step: str, owner: str, uid: int) -> list[dict]:
    """m38's token-file assertions, and the connector process runs as its file's owner."""
    return [*m38.connector_assertions(step, owner), a(step, "json.connectorUids", equals=[uid])]


def by_reference(binding: str, local_target: str, ref: str) -> dict:
    return {"bindingId": binding, "localTarget": local_target, "connectorRef": "${" + ref + "}"}


def removed(step: str, ref_matches: str = REF) -> list[dict]:
    return [res(step, "isError", equals=False), res(step, "structuredContent.deleted", equals=True),
            res(step, "structuredContent.connectorRef", matches=ref_matches)]


def journey(id_: str, description: str, extra_inputs: dict, reqs: list, steps: list, cleanup: list,
            allow: list, persist: list = (), minutes: int = 25) -> dict:
    return base.journey(
        id_, description,
        {"agent": base.AGENT.replace(base.RUST_VERSION, VERSION),
         "provider": "the release's Cloudflare provider executable, started as a user unit by typed calls",
         **extra_inputs, "files": FILES},
        reqs, steps, cleanup, allow=allow, persist=list(persist), optional=m38.OPTIONAL, minutes=minutes, gate=GATE)


# --- conn2.host ---------------------------------------------------------------------------------

ENV3 = "/home/opute/.config/opute/tunnels/c3.env"
UNIT3 = f"{m38.UNITS}/opute-cloudflared-c3.service"
TOKEN3 = "/home/opute/.config/opute/tunnels/c3.token"
BINARY3 = "/home/opute/.local/share/opute/tunnels/c3/cloudflared"
MANAGED = "# Managed by Opute Host Agent: public MCP tunnel"
# a 0.5.6 connector's files, which the next ensure migrates: an env file and a unit reading it
PLANT3 = (
    "install -d -o opute -g opute -m 0700 /home/opute/.config/opute /home/opute/.config/opute/tunnels && "
    f"printf '%s\\nOPUTE_CLOUDFLARED_TUNNEL_TOKEN=e2e-planted-%s\\n' '{MANAGED}' \"$(od -An -tx1 -N24 /dev/urandom "
    f"| tr -d ' \\n')\" > {ENV3} && chown opute:opute {ENV3} && chmod 0600 {ENV3} && "
    f"install -d -o opute -g opute -m 0755 /home/opute/.config/systemd {m38.UNITS} && "
    f"printf '%s\\n[Service]\\nEnvironmentFile=%%h/.config/opute/tunnels/c3.env\\n' '{MANAGED}' > {UNIT3} && "
    f"chown opute:opute {UNIT3} && chmod 0600 {UNIT3} && stat -c '%a %U' {ENV3} && grep -c EnvironmentFile {UNIT3}")
# what the host connectors' teardown leaves: emptied directories, and the provider's shared host cloudflared,
# which other host connectors may run
LEFT = ["files//home/opute/.config/opute-cloudflare", "files//home/opute/.config/opute/tunnels",
        "files//home/opute/.local/share/opute/tunnels", "files//home/opute/.local/share/opute/tunnels/c3",
        "files//home/opute/.local/share/opute/providers",
        "files//home/opute/.local/share/opute/providers/com.opute.cloudflare",
        "files//home/opute/.local/share/opute/providers/com.opute.cloudflare/bin",
        "files//home/opute/.local/share/opute/providers/com.opute.cloudflare/bin/cloudflared"]


# a host connector without an endpoint leaves only the token directory and the shared cloudflared
HOST_LEFT = [p for p in LEFT if "/tunnels" not in p]


def files_gone(id_: str, paths: list[str], unit: str, confirms: list[str]) -> dict:
    """Each path still present, by name, then whether the user unit is active."""
    tests = "; ".join(f"test -e {p} && echo {p}" for p in paths)
    return {"id": id_, "confirms": confirms, "guest": (
        f"{tests}; runuser -u opute -- env XDG_RUNTIME_DIR=/run/user/$(id -u opute) systemctl --user "
        f"is-active {unit}; true")}


def conn_host() -> dict:
    origin = (f"install -d {m38.ORIGIN_DIR} && printf '<p>{m38.MARKER}</p>\\n' > {m38.ORIGIN_DIR}/index.html && "
              f"systemd-run --quiet --collect --unit=e2e-conn-origin --property=Restart=no "
              f"python3 -m http.server {m38.ORIGIN_PORT} --bind 127.0.0.1 --directory {m38.ORIGIN_DIR} && "
              f"for i in $(seq 40); do curl -fsS http://127.0.0.1:{m38.ORIGIN_PORT}/ && break; sleep 0.25; done")
    state = " ".join(f"--state {s}" for s in STATE)
    c1, c2, ep = m38.host_args(1, "user"), m38.host_args(2, "system"), m38.endpoint_args()
    steps = setup() + [{"id": "origin", "guest": origin}]
    # c1: user scope
    steps += [*task("up1", "ensure_cloudflared_tunnel", c1, capture={"REF1": CONNECTOR_REF}),
              m38.fetch("page1", f"https://{m38.host(1)}/", [200], ["up1"]),
              {"id": "conn1", "guest": f"{CP} host --unit {c1['serviceName']} --scope user {state}",
               "confirms": ["up1"]},
              records("rec1", m38.tunnel_name(1), ["up1"])]
    # c2: system scope, refused before anything is minted
    steps += [*task("up2", "ensure_cloudflared_tunnel", c2),
              *m38.gone("none2", 2, ["up2"]),
              call("noneStatus2", "get_cloudflare_tunnel_status", c2),
              records("rec2", m38.tunnel_name(2), ["up2"]),
              {"id": "conn2", "guest": f"{CP} host --unit {c2['serviceName']} --scope system", "confirms": ["up2"]}]
    # c3: an endpoint, over a planted 0.5.6 connector's env file and unit
    steps += [{"id": "plant3", "guest": PLANT3},
              *task("up3", "ensure_cloudflared_tunnel", ep, capture={"REF3": CONNECTOR_REF}),
              m38.fetch("page3", f"https://{m38.host(3)}/mcp", [401, 405], ["up3"]),
              {"id": "conn3", "guest": f"{CP} host --unit opute-cloudflared-c3.service --scope user {state}",
               "confirms": ["up3"]},
              {"id": "env3", "guest": f"test -e {ENV3} && echo env-file; true", "confirms": ["up3", "plant3"]},
              records("rec3", m38.tunnel_name(3), ["up3"])]
    # removal by reference alone, then again: a reference already removed is gone
    steps += [*task("down1", "remove_host_exposure", by_reference("c1", c1["localTarget"], "REF1")),
              *m38.gone("gone1", 1, ["down1"]),
              call("status1", "get_cloudflare_tunnel_status", c1),
              files_gone("files1", [f"{m38.UNITS}/{c1['serviceName']}",
                                    "/home/opute/.config/opute-cloudflare/opute-cloudflare-e2e-c1.token"],
                         c1["serviceName"], ["down1"]),
              *task("again1", "remove_host_exposure", by_reference("c1", c1["localTarget"], "REF1")),
              records("unrec1", m38.tunnel_name(1), ["down1", "again1"]),
              *task("down3", "remove_host_exposure", by_reference("c3", ep["localTarget"], "REF3")),
              *m38.gone("gone3", 3, ["down3"]),
              call("status3", "get_cloudflare_tunnel_status", ep),
              files_gone("files3", [UNIT3, TOKEN3, ENV3, BINARY3], "opute-cloudflared-c3.service", ["down3"]),
              records("unrec3", m38.tunnel_name(3), ["down3"]),
              m38.leaks(), *m38.teardown_provider()]
    reqs = [m38.setup_requirement(),
            req(SPEC, TOKEN_RULE,
                res("up1", "isError", equals=False), res("up1", "structuredContent.runToken", equals="[redacted]"),
                res("up1", "content[0].text", contains='"runToken":"[redacted]"'),
                a("page1", "response.status", equals=200), a("page1", "response.tlsVerified", equals=True),
                a("page1", "response.body", contains=m38.MARKER),
                *connector("conn1", "opute", OPUTE_UID), a("conn1", "json.stateHits", equals=[]),
                scenario="A user-scope host connector carries traffic from e2e-c1 to its origin; its unit names "
                         "--token-file and a 0600 file owned by opute, its process runs as opute, and no unit, argv, "
                         "environment, journal, state file or connector record holds the token"),
            req(RSPEC, RECORDED,
                res("up1", "structuredContent.connectorRef", matches=REF), *recorded("rec1", "hostUnit"),
                res("up3", "structuredContent.connectorRef", matches=REF), *recorded("rec3", "publicMcp"),
                scenario="Each ensure that mints a tunnel returns a connectorRef and keeps a 0600 record of it in a "
                         "0700 directory; the record's fields are its reference, tunnel, hostnames and connector"),
            req(RSPEC, ADMISSION,
                res("up2", "isError", equals=True),
                res("up2", "content[0].text", contains="a system-scope host connector cannot be placed"),
                *m38.gone_assertions("none2", "noneStatus2"), *unrecorded("rec2"),
                a("conn2", "json.unitPresent", equals=False),
                scenario="A system-scope host connector is refused before anything is minted: no tunnel, CNAME, "
                         "record or unit exists for e2e-c2 (Q-M38-4)"),
            req(SPEC, MIGRATION,
                a("plant3", "stdout", equals="600 opute\n1\n"),
                res("up3", "isError", equals=False), res("up3", "structuredContent.runToken", equals="[redacted]"),
                a("page3", "response.status", **{"in": [401, 405]}),
                *connector("conn3", "opute", OPUTE_UID), a("conn3", "json.environmentFile", equals=False),
                a("conn3", "json.tokenFile", equals=TOKEN3), a("conn3", "json.stateHits", equals=[]),
                a("env3", "stdout", equals=""),
                scenario="Over a 0.5.6 connector's env file and unit, ensure_public_mcp_tunnel writes the .token "
                         "file and a --token-file unit, restarts the connector and removes the env file; the "
                         "running connector's environment holds no token (Q-M38-1)"),
            req(RSPEC, ONE_TEARDOWN,
                *removed("down1"), *m38.gone_assertions("gone1", "status1"),
                a("files1", "stdout", equals="inactive\n"), *unrecorded("unrec1"),
                *removed("again1"),
                scenario="Removal by connectorRef alone stops the connector and removes its unit and token file, "
                         "then the CNAME and tunnel, then the record; a second removal by the same reference "
                         "finds it gone"),
            req(PSPEC, REMOVAL,
                *removed("down3"), *m38.gone_assertions("gone3", "status3"),
                a("files3", "stdout", equals="inactive\n"), *unrecorded("unrec3"),
                *m38.leak_assertions(), *m38.teardown_assertions(),
                scenario="Removing the endpoint connector by its reference runs remove_public_mcp_tunnel: its unit, "
                         "token file, env file and binary are gone, then the CNAME and tunnel (Q-M38-3, K5)")]
    cleanup = [*m38.revive(),
               *task("cleanDown1", "remove_host_exposure", c1), *task("cleanDown3", "remove_host_exposure", ep),
               m38.clean_setup("runuser -u opute -- env XDG_RUNTIME_DIR=/run/user/$(id -u opute) systemctl --user "
                               f"disable --now opute-cloudflared-c3.service 2>/dev/null; rm -f {UNIT3}; "
                               + m38.LEFT_CLEAN + STATE_CLEAN)]
    return journey(
        "conn2.host",
        "Host-placed Cloudflare connectors under D57 on the live account: e2e-c1 in user scope, e2e-c2 in system "
        "scope (refused before minting) and e2e-c3 with an endpoint over a planted 0.5.6 connector; each is "
        "fetched through Cloudflare, probed for its token file and record, and removed by its connectorRef.",
        {"hostnames": "e2e-c1/2/3-<run>.opute.io, CNAMEs the provider creates in the owner's opute.io zone and removes"},
        reqs, steps, cleanup, allow=m38.EFFECTS + m38.ORIGIN_EFFECTS + LEFT + RECORD_DIRS)


# --- conn2.restart ------------------------------------------------------------------------------

def pid(unit: str, user: bool = False) -> str:
    ctl = ("runuser -u opute -- env XDG_RUNTIME_DIR=/run/user/$(id -u opute) systemctl --user" if user
           else "systemctl")
    return f"{ctl} show -p MainPID --value {unit}"


def conn_restart() -> dict:
    """c7: the record outlives a restart of the agent and of the provider."""
    origin = (f"install -d {m38.ORIGIN_DIR} && printf '<p>{m38.MARKER}</p>\\n' > {m38.ORIGIN_DIR}/index.html && "
              f"systemd-run --quiet --collect --unit=e2e-conn-origin --property=Restart=no "
              f"python3 -m http.server {m38.ORIGIN_PORT} --bind 127.0.0.1 --directory {m38.ORIGIN_DIR} && "
              f"for i in $(seq 40); do curl -fsS http://127.0.0.1:{m38.ORIGIN_PORT}/ && break; sleep 0.25; done")
    c7 = m38.host_args(7, "user")
    provider = "opute-provider-cloudflare.service"
    steps = setup() + [
        {"id": "origin", "guest": origin},
        *task("up7", "ensure_cloudflared_tunnel", c7, capture={"REF7": CONNECTOR_REF}),
        m38.fetch("page7", f"https://{m38.host(7)}/", [200], ["up7"]),
        records("rec7", m38.tunnel_name(7), ["up7"]),
        {"id": "pids7", "guest": (f"mkdir -p /opt/opute-e2e/guest && {pid(base.UNIT)} > /opt/opute-e2e/guest/agent7.pid "
                                  f"&& {pid(provider, user=True)} > /opt/opute-e2e/guest/provider7.pid && "
                                  "cat /opt/opute-e2e/guest/agent7.pid /opt/opute-e2e/guest/provider7.pid")},
        {"id": "restart7", "guest": (
            f"systemctl restart {base.UNIT} && runuser -u opute -- env XDG_RUNTIME_DIR=/run/user/$(id -u opute) "
            f"systemctl --user restart {provider} && {base.WAIT_HEALTH.format(port=3014)} && "
            f"for i in $(seq 60); do ss -ltnH 'sport = :{m38.PROVIDER['port']}' | grep -q . && break; sleep 0.5; done; "
            f"[ \"$({pid(base.UNIT)})\" != \"$(cat /opt/opute-e2e/guest/agent7.pid)\" ] && echo agent; "
            f"[ \"$({pid(provider, user=True)})\" != \"$(cat /opt/opute-e2e/guest/provider7.pid)\" ] && echo provider; "
            "rm -f /opt/opute-e2e/guest/agent7.pid /opt/opute-e2e/guest/provider7.pid"),
         "confirms": ["pids7"]},
        {"id": "listed7", "guest": e7.listed("remove_host_exposure"), "confirms": ["restart7"]},
        *task("down7", "remove_host_exposure", by_reference("c7", c7["localTarget"], "REF7")),
        *m38.gone("gone7", 7, ["down7"]),
        call("status7", "get_cloudflare_tunnel_status", c7),
        files_gone("files7", [f"{m38.UNITS}/{c7['serviceName']}",
                              "/home/opute/.config/opute-cloudflare/opute-cloudflare-e2e-c7.token"],
                   c7["serviceName"], ["down7"]),
        records("unrec7", m38.tunnel_name(7), ["down7"]),
        m38.leaks(), *m38.teardown_provider()]
    reqs = [m38.setup_requirement(),
            req(RSPEC, RECORDED,
                res("up7", "isError", equals=False), res("up7", "structuredContent.connectorRef", matches=REF),
                a("page7", "response.status", equals=200), a("page7", "response.body", contains=m38.MARKER),
                *recorded("rec7", "hostUnit"),
                a("pids7", "stdout", matches="^[1-9][0-9]*\n[1-9][0-9]*\n$"),
                a("restart7", "stdout", contains="agent\nprovider\n"), a("listed7", "json.listed", equals=True),
                *removed("down7"), *m38.gone_assertions("gone7", "status7"),
                a("files7", "stdout", equals="inactive\n"), *unrecorded("unrec7"),
                *m38.leak_assertions(), *m38.teardown_assertions(),
                scenario="The agent and the provider restart between the ensure and the removal; removal by the "
                         "connectorRef still stops the connector, removes its unit and token file, then the CNAME, "
                         "the tunnel and the record")]
    cleanup = [*m38.revive(), *task("cleanDown7", "remove_host_exposure", c7),
               m38.clean_setup(m38.LEFT_CLEAN + STATE_CLEAN)]
    return journey(
        "conn2.restart",
        "A host connector for e2e-c7 on the live account; the agent's unit and the provider's unit restart between "
        "its ensure and its removal by connectorRef, which still removes everything the ensure created.",
        {"hostnames": "e2e-c7-<run>.opute.io, a CNAME the provider creates in the owner's opute.io zone and removes"},
        reqs, steps, cleanup, allow=m38.EFFECTS + m38.ORIGIN_EFFECTS + HOST_LEFT + RECORD_DIRS)


# --- conn2.container ----------------------------------------------------------------------------

def conn_container() -> dict:
    args, uri, name = m38.container_args(), f"container:local:{m38.CONTAINER}", m38.CONTAINER
    steps = setup() + [
        *task("up4", "ensure_cloudflared_tunnel", args, timeout=900, capture={"REF4": CONNECTOR_REF}),
        m38.guest_origin("origin4", uri, f"<p>{m38.MARKER} c4</p>"),
        m38.fetch("page4", f"https://{m38.host(4)}/", [200], ["up4", "origin4"]),
        {"id": "conn4", "guest": f"{CP} guest --instance {name} --unit opute-cloudflare-tunnel.service",
         "confirms": ["up4"]},
        records("rec4", m38.tunnel_name(4), ["up4"]),
        *task("down4", "remove_host_exposure", by_reference("c4", args["localTarget"], "REF4")),
        *m38.gone("gone4", 4, ["down4"]),
        call("status4", "get_cloudflare_tunnel_status", args),
        {"id": "left4", "guest": f"incus exec {name} -- sh -c 'test -e /etc/opute-cloudflare/tunnel-token && "
                                 "echo token-file; test -e /etc/systemd/system/opute-cloudflare-tunnel.service && "
                                 "echo unit; true'", "confirms": ["down4"]},
        records("unrec4", m38.tunnel_name(4), ["down4"]),
        *task("delete4", "delete_vm", {"uri": uri}),
        m38.guest_gone("guest4", [name], ["delete4"]),
        m38.leaks(), *m38.teardown_provider()]
    reqs = [m38.setup_requirement(),
            req(SPEC, TOKEN_RULE,
                res("up4", "isError", equals=False), res("up4", "structuredContent.runToken", equals="[redacted]"),
                direct("origin4", "structuredContent.exitCode", equals=0),
                a("page4", "response.status", equals=200), a("page4", "response.body", contains=f"{m38.MARKER} c4"),
                a("conn4", "json.unitPresent", equals=True),
                a("conn4", "json.tokenFile", equals="/etc/opute-cloudflare/tunnel-token"),
                a("conn4", "json.dirMode", equals="0o700"), *connector("conn4", "root", 0),
                a("conn4", "json.hostJournalHolds", equals=False),
                scenario=f"A container connector in {name}: its unit names --token-file and a 0600 root-owned "
                         "file, its process runs as root, traffic reaches the container's origin, and no unit, "
                         "argv, environment or journal holds the token"),
            req(RSPEC, ONE_TEARDOWN,
                res("up4", "structuredContent.connectorRef", matches=REF), *recorded("rec4", "container"),
                *removed("down4"), *m38.gone_assertions("gone4", "status4"),
                a("left4", "stdout", equals=""), *unrecorded("unrec4"),
                res("delete4", "isError", equals=False), a("guest4", "stdout", equals="0\n"),
                *m38.leak_assertions(), *m38.teardown_assertions(),
                scenario="Removal by connectorRef stops and removes the container's connector unit and token file "
                         "before Cloudflare deletes the tunnel and CNAME, then the record; the container is deleted")]
    cleanup = [*m38.revive(), *task("cleanDown4", "remove_host_exposure", args),
               *task("cleanDelete4", "delete_vm", {"uri": uri}), m38.clean_setup(STATE_CLEAN)]
    return journey(
        "conn2.container",
        "A container-placed Cloudflare connector under D57 on the live account: e2e-c4's connector in a "
        "provisioned container, fetched through Cloudflare, probed, and removed by its connectorRef.",
        {"connector": "cloudflared 2026.8.2, downloaded in the container and checked against its sha256",
         "hostnames": "e2e-c4-<run>.opute.io, a CNAME the provider creates in the owner's opute.io zone and removes"},
        reqs, steps, cleanup, allow=m38.EFFECTS + m38.CONTAINER_PERSIST + RECORD_DIRS,
        persist=m38.CONTAINER_PERSIST)


# --- conn2.ha -----------------------------------------------------------------------------------

def conn_ha() -> dict:
    unit_name = m38.HA_UNIT.format(tunnel=m38.tunnel_name(6))
    vms = m38.HA_VMS
    remove_args = {"targetUri": f"vm:local:{vms[0]}", "endpointRef": "${EREF6}"}
    steps = setup(m38.HA_ACTIVATE)
    for i, name in enumerate(vms):
        steps += [*task(f"vm{i}", "provision_vm", {"name": name, "instanceType": "virtual-machine",
                                                    "image": "parity-noble-vm", "cpus": 1, "memory": "1GiB",
                                                    "disk": "10GiB"}, timeout=900),
                  call(f"ready{i}", "get_vm_info", {"uri": f"vm:local:{name}"},
                       until={"path": "response.body.result.structuredContent.agentReady", "in": [True]},
                       timeout=300, interval=5),
                  m38.ha_origin(f"origin{i}", name),
                  {"id": f"served{i}", "confirms": [f"vm{i}", f"origin{i}"], "guest": (
                      f"incus list {name} -c s -f csv; incus exec {name} -- curl -ks https://127.0.0.1:6443/version")}]
    steps += [
        *task("up6", "opute.capability.public-ingress.ensure", m38.ha_args(), timeout=900,
              capture={"EREF6": "response.body.result.result.structuredContent.endpointRef"}),
        m38.fetch("page6", f"https://{m38.host(6)}/version", [200], ["up6"]),
        *[{"id": f"conn6{i}", "guest": f"{CP} guest --instance {name} --unit {unit_name}", "confirms": ["up6"]}
          for i, name in enumerate(vms)],
        records("rec6", m38.tunnel_name(6), ["up6"]),
        # D57: the published removal stops both VMs' connectors, then deletes the tunnel; the VMs stay up
        *task("down6", "opute.capability.public-ingress.remove", remove_args, timeout=900),
        *m38.gone("gone6", 6, ["down6"]),
        *[{"id": f"left6{i}", "guest": f"{CP} guest --instance {name} --unit {unit_name}", "confirms": ["down6"]}
          for i, name in enumerate(vms)],
        *task("again6", "opute.capability.public-ingress.remove", remove_args),
        records("unrec6", m38.tunnel_name(6), ["down6", "again6"]),
        *m38.tunneling_reload("ha"),
        {"id": "haCatalog", "mcp": "tools/list"},
        call("status6", "get_cloudflare_tunnel_status", m38.ha_down_args()),
        *[s for i, name in enumerate(vms) for s in task(f"delete{i}", "delete_vm", {"uri": f"vm:local:{name}"})],
        m38.guest_gone("guests6", vms, ["delete0", "delete1"]),
        m38.leaks(), *m38.teardown_provider()]
    origin_asserts = [x for i in range(len(vms)) for x in (
        res(f"vm{i}", "isError", equals=False), direct(f"ready{i}", "structuredContent.agentReady", equals=True),
        direct(f"origin{i}", "structuredContent.exitCode", equals=0),
        a(f"served{i}", "stdout", equals=f"RUNNING\n{m38.MARKER} {vms[i]}\n"))]
    reqs = [m38.setup_requirement(m38.HA_ACTIVATE),
            req(SPEC, TOKEN_RULE,
                *origin_asserts, res("up6", "isError", equals=False),
                res("up6", "structuredContent.targetCount", equals=2),
                a("page6", "response.status", equals=200), a("page6", "response.body", matches=f"{m38.MARKER} e2e-c6[ab]"),
                *[x for i in range(len(vms)) for x in (
                    a(f"conn6{i}", "json.unitPresent", equals=True),
                    a(f"conn6{i}", "json.dirMode", equals="0o700"), *connector(f"conn6{i}", "root", 0),
                    a(f"conn6{i}", "json.hostJournalHolds", equals=False))],
                scenario="An HA endpoint over two VMs: each VM's connector names --token-file and a 0600 root-owned "
                         "file and runs as root; the host reaches a VM's 6443 stand-in through Cloudflare; no unit, "
                         "argv, environment or journal holds the token"),
            req(RSPEC, HA_REMOVAL,
                res("up6", "structuredContent.endpointRef", matches="^mesh-[0-9a-f]{36}$"),
                *recorded("rec6", "haGuests"),
                res("down6", "isError", equals=False), res("down6", "structuredContent.deleted", equals=True),
                res("down6", "structuredContent.targetCount", equals=2),
                *[a(f"left6{i}", "json.unitPresent", equals=False) for i in range(len(vms))],
                *unrecorded("unrec6"),
                res("again6", "isError", equals=False), res("again6", "structuredContent.deleted", equals=True),
                res("again6", "structuredContent.targetUri", absent=True),
                a("gone6Dns", "response.json.Answer", absent=True),
                direct("haTunnelAct", "isError", **{"in": [False, "<absent>"]}),
                direct("haReload", "isError", **{"in": [False, "<absent>"]}), a("haListed", "json.listed", equals=True),
                direct("status6", "structuredContent.tunnelId", equals=""),
                res("delete0", "isError", equals=False), res("delete1", "isError", equals=False),
                a("guests6", "stdout", equals="0\n"), *m38.leak_assertions(), *m38.teardown_assertions(),
                scenario="opute.capability.public-ingress.remove with the endpointRef stops both VMs' connectors "
                         "while they run, then deletes the CNAME, the tunnel and the record; a second call finds the "
                         "reference gone (Q-M38-3, K4)")]
    cleanup = [*[s for i, name in enumerate(vms) for s in task(f"cleanDelete{i}", "delete_vm",
                                                                 {"uri": f"vm:local:{name}"})],
               *m38.revive(), *m38.tunneling_reload("clean"),
               *task("cleanDown6", "remove_host_exposure", m38.ha_down_args()), m38.clean_setup(STATE_CLEAN)]
    return journey(
        "conn2.ha",
        "An HA public-ingress endpoint under D57 on the live account: two VMs serve a TLS stand-in on 6443; "
        "public-ingress.ensure creates e2e-c6's tunnel and a connector in each VM; public-ingress.remove with its "
        "endpointRef removes them while the VMs run; the VMs are then deleted.",
        {"connector": "the provider's pinned cloudflared, downloaded by the provider and staged in each VM",
         "hostnames": "e2e-c6-<run>.opute.io, a CNAME the provider creates in the owner's opute.io zone and removes"},
        reqs, steps, cleanup, allow=m38.EFFECTS + m38.VM_PERSIST + [f"files/{m38.TUNNEL_ACT}"] + RECORD_DIRS,
        persist=m38.VM_PERSIST)


# --- conn2.kubernetes ---------------------------------------------------------------------------

def conn_kubernetes() -> dict:
    """e2e-7's public site with the hostname e2e-c5-<run>, probed while it serves (as m38's conn.kubernetes)."""
    patched = {"REL": m38.REL, "HOST": m38.host(5), "TUNNEL": m38.tunnel_name(5), "DOH": m38.DOH + m38.host(5),
               "TUNNEL_ARGS": {**e7.TUNNEL_ARGS, "hostname": m38.host(5), "tunnelName": m38.tunnel_name(5)}}
    saved = {k: getattr(e7, k) for k in patched}
    for k, v in patched.items():
        setattr(e7, k, v)
    try:
        steps, reqs, cleanup = e7.steps(), e7.requirements(), e7.cleanup()
    finally:
        for k, v in saved.items():
            setattr(e7, k, v)
    at = next(i for i, step in enumerate(steps) if step["id"] == "page") + 1
    steps[at:at] = [{"id": "conn5", "confirms": ["upStart"], "guest": (
                        f"{CP} pod --instance {e7.NAME} --namespace cloudflare-connector --deployment cloudflared")},
                    records("rec5", m38.tunnel_name(5), ["upStart"])]
    gone_at = next(i for i, step in enumerate(steps) if step["id"] == "tunnelGone") + 1
    steps[gone_at:gone_at] = [records("unrec5", m38.tunnel_name(5), ["tunnelGone"])]
    steps.insert(next(i for i, step in enumerate(steps) if step["id"] == "leakCopy") + 1,
                 {"id": "probeCopy", "copy": "connprobe2", "to": "/opt/opute-e2e/guest/connprobe2.py"})
    for r in reqs:
        r["spec"] = m38.archived(r["spec"])
    uid = 65532
    reqs.append(req(SPEC, TOKEN_RULE,
                    a("conn5", "json.deploymentPresent", equals=True), a("conn5", "json.tokenFileFlag", equals=True),
                    a("conn5", "json.secretName", equals="cloudflared-token"),
                    a("conn5", "json.readOnlyMount", equals=True), a("conn5", "json.envFromSecret", equals=False),
                    a("conn5", "json.defaultMode", equals="0o440"),
                    a("conn5", "json.podSecurity.fsGroup", equals=uid),
                    a("conn5", "json.containerSecurity.runAsUser", equals=uid),
                    a("conn5", "json.containerSecurity.runAsGroup", equals=uid),
                    a("conn5", "json.containerSecurity.runAsNonRoot", equals=True),
                    a("conn5", "json.containerSecurity.readOnlyRootFilesystem", equals=True),
                    a("conn5", "json.containerSecurity.allowPrivilegeEscalation", equals=False),
                    a("conn5", "json.projectedFiles", equals=[f"440 0 {uid}"]),
                    a("conn5", "json.connectorUids", equals=[uid]),
                    a("conn5", "json.tokenLength", gte=100), a("conn5", "json.specHolds", equals=False),
                    a("conn5", "json.podsHold", equals=False), a("conn5", "json.readyReplicas", equals="1"),
                    a("conn5", "json.connectorProcesses", gte=1), a("conn5", "json.readsTokenFile", equals=True),
                    a("conn5", "json.argvHolds", equals=0), a("conn5", "json.environHolds", equals=0),
                    a("conn5", "json.journalHolds", equals=False), a("conn5", "json.hostJournalHolds", equals=False),
                    scenario="The Kubernetes connector runs as 65532 with a read-only root filesystem and no "
                             "privilege escalation, and reads --token-file from a read-only Secret volume projected "
                             "0440, owner root, group 65532; it serves the site while no spec, pod, argv, "
                             "environment or journal holds the token (Q-M38-2)"))
    reqs.append(req(RSPEC, ONE_TEARDOWN, *recorded("rec5", "kubernetes"), *unrecorded("unrec5"),
                    scenario="The site recipe's ensure records the Kubernetes connector; its teardown recipe's "
                             "remove_host_exposure finds the record by tunnel name and removes it with the tunnel"))
    cleanup.append({"id": "cleanProbe", "guest": "rm -f /opt/opute-e2e/guest/connprobe2.py; " + STATE_CLEAN})
    inputs = {**e7.INPUTS, "agent": base.AGENT.replace(base.RUST_VERSION, VERSION),
              "hostname": f"{m38.host(5)}, a CNAME the Cloudflare provider creates in the owner's opute.io zone and removes",
              "files": {**e7.FILES, "connprobe2": FILES["connprobe2"], **CANDIDATE_FILES}}
    return base.journey(
        "conn2.kubernetes",
        "A Kubernetes-placed Cloudflare connector under D57 on the live account: e2e-7's public site recipe with "
        "the hostname e2e-c5-<run>; while the site serves, the probe reads the cloudflared Deployment, its security "
        "context and the token file the kubelet projected; the teardown recipe removes the connector's record with "
        "the CNAME, the tunnel and the guest.",
        inputs, reqs, steps, cleanup, allow=e7.EFFECTS + e7.PERSIST + RECORD_DIRS, persist=e7.PERSIST, minutes=30,
        gate=GATE, optional=e7.OPTIONAL)


JOURNEYS = [conn_host, conn_restart, conn_container, conn_ha, conn_kubernetes]


def render() -> dict[str, str]:
    return {f"{j['id']}.json": json.dumps(j, indent=1) + "\n" for j in (make() for make in JOURNEYS)}


if __name__ == "__main__":
    for name, text in render().items():
        (HERE / name).write_text(text)
        print(name)
