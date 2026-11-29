#!/usr/bin/env python3
"""Write the Cloudflare connector journeys (m38, gate e2e-connectors) as JSON.

  python3 evidence/e2e/journeys/make_connectors.py

Each journey installs the Cloudflare provider by typed calls, as e2e-7 does,
with the owner's credentials file copied into the VM unread. It then has the
provider create a dedicated tunnel and a CNAME in the owner's opute.io zone
for one connector placement. The journey fetches the hostname from the host
through Cloudflare, and `connprobe.py` reads the connector's unit or pod spec
and its token file. The probe never prints the token; it only says where the
token is. Teardown removes the tunnel and the CNAME through the provider; DNS
over HTTPS and the provider's status tool show both gone. Hostnames are
e2e-c<n>-<run>.opute.io and tunnels e2e-c<n>-<run>; the site's records and
tunnels are never named.

- conn.host: host placement in user and system scope, and host placement with
  an endpoint, which the provider hands to ensure_public_mcp_tunnel.
"""
from __future__ import annotations

import json
import os

import make_e2e1 as base
import make_e2e7 as e7
from make_e2e1 import HERE, a, inp, ok, req
from make_e2e3a import call, direct, res, task
from make_e2e4a import IMAGE_VOLUME, OPUTE_UID, USER_SESSION, VM_IMAGE_VOLUME

GATE = "e2e-connectors"
VERSION = os.environ.get("E2E_CONN_VERSION", "0.5.7")
SPEC = "openspec/specs/cloudflare-connector-token-file/spec.md"
TSPEC = "openspec/specs/public-tunnel-token-environment/spec.md"
REL = f"/opt/opute-e2e/releases/rust/v{VERSION}"
CANDIDATE = os.environ.get("E2E_CONN_CANDIDATE", "${PARITY}/e2e/release/rust-0.5.7-rc4")
CFG = "/home/opute/.config/opute-e2e-conn"
ENV = f"{CFG}/cloudflare.env"
UNITS = "/home/opute/.config/systemd/user"
CP = "python3 /opt/opute-e2e/guest/connprobe.py"
ORIGIN_DIR = "/opt/opute-e2e/conn-origin"
ORIGIN_PORT = 8791
MARKER = "e2e connector origin"
STATE = ["/home/opute/.config/opute", "/home/opute/.local/share/opute", "/home/opute/.config/opute-cloudflare"]
# a proxied CNAME answers only as A records at the edge, so its removal shows as an A query with no answer
DOH = "https://cloudflare-dns.com/dns-query?type=A&name="
TASKS_META = e7.ROOTS_META

PROVIDER = {"id": "cloudflare", "port": 4330, "activate": "cloudflare-activate-tunneling.yaml",
            "probe": "ensure_cloudflared_tunnel",
            "env": ["Environment=OPUTE_HOST_AGENT_ENDPOINT=http://127.0.0.1:3014/mcp",
                    "EnvironmentFile=/etc/opute/host-agent.env", f"EnvironmentFile={ENV}"],
            "descriptor": e7.PROVIDERS[1]["descriptor"]}
CANDIDATE_FILES = {"candidate": inp(CANDIDATE + "/host-agent-linux-x64.gz"),
                   "providerCandidate": inp(CANDIDATE + "/opute-provider-cloudflare-linux-x64")}
FILES = {**base.TOOL_FILES, **CANDIDATE_FILES, "connprobe": inp("${REPO}/evidence/e2e/guest-tools/connprobe.py"),
         "leakcheck": inp("${REPO}/evidence/e2e/guest-tools/leakcheck.py"),
         # the owner's file: never pinned, never read into a record
         "cloudflareEnv": {"path": "${PARITY}/minimal-site/cloudflare.env", "secret": True,
                           "secretKeys": ["CLOUDFLARE_API_TOKEN"]}}


def host(n: int) -> str:
    return f"e2e-c{n}-${{RUN}}.opute.io"


def tunnel_name(n: int) -> str:
    return f"e2e-c{n}-${{RUN}}"


def unit(p: dict) -> str:
    return "\n".join(["[Unit]", f"Description=Opute {p['id']} provider (m38)", "", "[Service]",
                      f"Environment=OPUTE_PROVIDER_PORT={p['port']}", *p["env"],
                      f"ExecStart={REL}/opute-provider-{p['id']}-linux-x64", "Restart=on-failure", "",
                      "[Install]", "WantedBy=default.target", ""])


def setup(activate: str = "") -> list[dict]:
    # the general activation publishes the HA tools; the tunneling one the tunnel tools
    p = {**PROVIDER, "activate": activate or PROVIDER["activate"],
         "probe": "opute.capability.public-ingress.ensure" if activate else PROVIDER["probe"]}
    name, act = f"opute-provider-{p['id']}", f"{CFG}/{p['id']}-activate.yaml"
    desc = {**p["descriptor"], "server": {"transport": "streamable_http", "endpoint": f"http://127.0.0.1:{p['port']}/mcp"}}
    activation = {act: (HERE / "inputs" / p["activate"]).read_text()}
    return base.TOOL_STEPS + [
        {"id": "probeCopy", "copy": "connprobe", "to": "/opt/opute-e2e/guest/connprobe.py"},
        {"id": "leakCopy", "copy": "leakcheck", "to": "/opt/opute-e2e/guest/leakcheck.py"},
        {"id": "envCopy", "copy": "cloudflareEnv", "to": ENV, "mode": "0600"},
        {"id": "envOwner", "guest": f"chown -R opute:opute {CFG} && stat -c '%a %U' {ENV}"},
        call("supervisor", "ensure_host_service_supervisor", {}),
        {"id": "linger", "confirms": ["supervisor"], "guest": (
            "for i in $(seq 100); do [ -S /run/user/$(id -u opute)/bus ] && break; sleep 0.1; done; "
            "loginctl show-user opute -p Linger --value; test -S /run/user/$(id -u opute)/bus && echo bus")},
        call("providerUnit", "ensure_host_file",
             {"path": f"{UNITS}/{name}.service", "content": unit(p), "mode": 0o644, "scope": "user"}),
        call("providerStart", "set_host_service_state",
             {"uri": f"host-service:local:user/{name}", "state": "restart", "scope": "user"}),
        call("providerActivation", "ensure_host_file",
             {"path": act, "content": e7.literal(activation[act]), "mode": 0o644, "scope": "user"}),
        {"id": "providerPort", "guest": f"for i in $(seq 60); do ss -ltnH 'sport = :{p['port']}' | grep -q . && break; "
                                        f"sleep 0.5; done; ss -ltnH 'sport = :{p['port']}' | awk '{{print $4}}'",
         "confirms": ["providerUnit", "providerStart"]},
        e7.written("providerActivationFile", activation, "providerActivation"),
        # both pinned activation recipes have mode "activate"; the general one is chosen by its pinned sha256
        call("providerInstall", "opute.provider.install",
             {"descriptor": desc, "activate": True, "recipeSource": act,
              **({"sha256": "sha256:" + e7.sha256(activation[act])} if activate else {})}),
        {"id": "providerListed", "guest": e7.listed(p["probe"]), "confirms": ["providerInstall"]},
        {"id": "catalog", "mcp": "tools/list"},
    ]


def setup_requirement(activate: str = "") -> dict:
    return req(SPEC, "A Cloudflare connector reads its run token from a private file",
               a("envOwner", "stdout", equals="600 opute\n"),
               direct("supervisor", "structuredContent.status", equals="ready"),
               a("linger", "stdout", equals="yes\nbus\n"),
               *[direct(s, "isError", **{"in": [False, "<absent>"]})
                 for s in ("providerUnit", "providerStart", "providerActivation", "providerInstall")],
               a("providerPort", "stdout", equals=f"127.0.0.1:{PROVIDER['port']}\n"),
               a("providerActivationFile", "stdout",
                 equals=e7.digests({f"{CFG}/cloudflare-activate.yaml": (HERE / "inputs" / (activate or PROVIDER["activate"])).read_text()})),
               a("providerListed", "json.listed", equals=True),
               scenario="Setup: the Cloudflare provider, started as a user unit with the owner's credentials file "
                        "and installed by opute.provider.install, publishes its tools")


PROVIDER_UNIT = f"{UNITS}/opute-provider-cloudflare.service"
PROVIDER_ACT = f"{CFG}/cloudflare-activate.yaml"


def teardown_provider() -> list[dict]:
    name = "opute-provider-cloudflare"
    return [call("providerStop", "set_host_service_state",
                 {"uri": f"host-service:local:user/{name}", "state": "stop", "scope": "user"}),
            {"id": "providerStopped", "confirms": ["providerStop"], "guest": (
                f"for i in $(seq 40); do ss -ltnH 'sport = :{PROVIDER['port']}' | grep -q . || break; sleep 0.25; done; "
                f"ss -ltnH 'sport = :{PROVIDER['port']}' | wc -l")},
            *e7.removal("providerUnitRemove", PROVIDER_UNIT),
            *e7.removal("providerActivationRemove", PROVIDER_ACT),
            {"id": "providerFiles", "confirms": ["providerUnitRemove", "providerActivationRemove"],
             "guest": f"ls {PROVIDER_UNIT} {PROVIDER_ACT} 2>/dev/null | wc -l"}]


def teardown_assertions() -> list[dict]:
    return [direct("providerStop", "isError", **{"in": [False, "<absent>"]}),
            a("providerStopped", "stdout", equals="0\n"),
            res("providerUnitRemove", "isError", equals=False), res("providerActivationRemove", "isError", equals=False),
            a("providerFiles", "stdout", equals="0\n")]


def gone(id_: str, n: int, confirms: list[str]) -> list[dict]:
    """The CNAME no longer answers and the provider finds no tunnel."""
    return [{"id": f"{id_}Dns", "fetch": DOH + host(n), "headers": {"Accept": "application/dns-json"},
             "until": {"path": "response.body", "matches": "^(?![\\s\\S]*\"Answer\")"}, "retryTimeout": 360,
             "interval": 10, "confirms": confirms}]


def gone_assertions(id_: str, status: str) -> list[dict]:
    return [a(f"{id_}Dns", "response.json.Status", **{"in": [0, 3]}), a(f"{id_}Dns", "response.json.Answer", absent=True),
            direct(status, "structuredContent.routed", equals=False),
            direct(status, "structuredContent.tunnelId", equals="")]


def fetch(id_: str, url: str, statuses: list[int], confirms: list[str]) -> dict:
    return {"id": id_, "fetch": url, "until": {"path": "response.status", "in": statuses}, "retryTimeout": 300,
            "interval": 10, "confirms": confirms}


def connector_assertions(step: str, owner: str, mode: str = "0o600") -> list[dict]:
    return [a(step, "json.tokenFileFlag", equals=True), a(step, "json.environmentFile", equals=False),
            a(step, "json.mode", equals=mode), a(step, "json.owner", equals=owner),
            a(step, "json.tokenLength", gte=100), a(step, "json.unitHolds", equals=False),
            a(step, "json.connectorProcesses", gte=1), a(step, "json.readsTokenFile", equals=True),
            a(step, "json.argvHolds", equals=0), a(step, "json.environHolds", equals=0),
            a(step, "json.journalHolds", equals=False), a(step, "json.active", equals="active")]


# What every journey leaves until cleanup: the owner's file, the user manager the provider unit needs and the
# origin. The user bus may have only its socket active at inspection.
EFFECTS = USER_SESSION + [
    "files//home/opute/.config/opute-e2e-conn", "files//home/opute/.config/opute-e2e-conn/cloudflare.env",
    "files//home/opute/.config/systemd", "files//home/opute/.config/systemd/user"]
OPTIONAL = dict.fromkeys(("opute/units/dbus.service", f"processes//user.slice/user-{OPUTE_UID}.slice/"
                          f"user@{OPUTE_UID}.service/session.slice/dbus.service dbus-daemon"),
                         "The user bus may only have its socket active at inspection")
ORIGIN_EFFECTS = ["files//opt/opute-e2e/conn-origin", "files//opt/opute-e2e/conn-origin/index.html",
                  "processes//system.slice/e2e-conn-origin.service python3", f"sockets/tcp 127.0.0.1:{ORIGIN_PORT} python3",
                  "system/unitFiles/e2e-conn-origin.service", "system/units/e2e-conn-origin.service"]


TUNNEL_ACT = f"{CFG}/cloudflare-activate-tunneling.yaml"


def provider_desc() -> dict:
    p = PROVIDER
    return {**p["descriptor"], "server": {"transport": "streamable_http", "endpoint": f"http://127.0.0.1:{p['port']}/mcp"}}


def tunneling_reload(prefix: str) -> list[dict]:
    """Reload the provider under its tunneling activation, which publishes the tunnel tools the HA teardown uses."""
    text = (HERE / "inputs" / PROVIDER["activate"]).read_text()
    return [call(f"{prefix}TunnelAct", "ensure_host_file",
                 {"path": TUNNEL_ACT, "content": e7.literal(text), "mode": 0o644, "scope": "user"}),
            # opute.provider.reload takes only a descriptor source; a forced install is the same reload
            call(f"{prefix}Reload", "opute.provider.install",
                 {"descriptor": provider_desc(), "activate": True, "recipeSource": TUNNEL_ACT, "force": True}),
            {"id": f"{prefix}Listed", "guest": e7.listed("remove_host_exposure"),
             "confirms": [f"{prefix}TunnelAct", f"{prefix}Reload"]}]


def revive() -> list[dict]:
    """Cleanup's first steps: the provider again, should the steps have stopped it, so the typed teardowns run."""
    name = "opute-provider-cloudflare"
    return [call("cleanUnit", "ensure_host_file",
                 {"path": PROVIDER_UNIT, "content": unit(PROVIDER), "mode": 0o644, "scope": "user"}),
            call("cleanStart", "set_host_service_state",
                 {"uri": f"host-service:local:user/{name}", "state": "restart", "scope": "user"}),
            {"id": "cleanPort", "guest": f"for i in $(seq 60); do ss -ltnH 'sport = :{PROVIDER['port']}' | grep -q . "
                                         "&& break; sleep 0.5; done; true"}]


def clean_setup(extra: str = "") -> dict:
    """Whatever the steps left: the origin, the provider and connector units, the files, the linger."""
    return {"id": "cleanSetup", "guest": (
        extra + "systemctl stop e2e-conn-origin 2>/dev/null; "
        "runuser -u opute -- env XDG_RUNTIME_DIR=/run/user/$(id -u opute) systemctl --user stop "
        "opute-provider-cloudflare 'opute-cloudflare-*' 'opute-cloudflared-*' 2>/dev/null; "
        "systemctl disable --now 'opute-cloudflare-*' 2>/dev/null; "
        f"rm -f {UNITS}/opute-provider-*.service {UNITS}/opute-cloudflare*.service "
        "/etc/systemd/system/opute-cloudflare-*.service; systemctl daemon-reload; "
        f"rmdir {UNITS} /home/opute/.config/systemd 2>/dev/null; "
        f"rm -rf {CFG} {ORIGIN_DIR} /etc/opute-cloudflare /home/opute/.config/opute-cloudflare "
        "/opt/opute-e2e/guest/connprobe.py /opt/opute-e2e/guest/leakcheck.py; "
        "loginctl disable-linger opute; true")}


def guest_gone(id_: str, names: list[str], confirms: list[str]) -> dict:
    return {"id": id_, "guest": "incus list -f csv -c n | grep -c -x -E '" + "|".join(names) + "'; true",
            "confirms": confirms}


def leaks() -> dict:
    return {"id": "leaks", "guest": f"python3 /opt/opute-e2e/guest/leakcheck.py --env {ENV} --key CLOUDFLARE_API_TOKEN"}


def leak_assertions() -> list[dict]:
    return [a("leaks", "json.apiToken.present", equals=True), a("leaks", "json.clean", equals=True)]


# --- conn.host ---------------------------------------------------------------------------------

HOST_TUNNELS = [  # (n, scope, unit owner): the placement that installs its connector
    (1, "user", "opute"),
]
# what the endpoint path (c3) and the user-scope connector leave after their teardown (findings K5): the
# public-MCP tunnel's env file and connector, and the shared cloudflared the provider installs
LEFT = ["files//home/opute/.config/opute-cloudflare", "files//home/opute/.config/opute/tunnels",
        "files//home/opute/.config/opute/tunnels/c3.env", "files//home/opute/.local/share/opute/tunnels",
        "files//home/opute/.local/share/opute/tunnels/c3", "files//home/opute/.local/share/opute/tunnels/c3/cloudflared",
        "files//home/opute/.local/share/opute/providers", "files//home/opute/.local/share/opute/providers/com.opute.cloudflare",
        "files//home/opute/.local/share/opute/providers/com.opute.cloudflare/bin",
        "files//home/opute/.local/share/opute/providers/com.opute.cloudflare/bin/cloudflared"]
LEFT_CLEAN = ("rm -rf /home/opute/.config/opute/tunnels /home/opute/.local/share/opute/tunnels "
              "/home/opute/.local/share/opute/providers; ")


def host_args(n: int, scope: str) -> dict:
    return {"bindingId": f"c{n}", "hostname": host(n), "tunnelName": tunnel_name(n),
            "localTarget": f"http://127.0.0.1:{ORIGIN_PORT}", "placement": "host", "scope": scope,
            "serviceName": f"opute-cloudflare-e2e-c{n}.service", "manageHostConnector": True}


def endpoint_args() -> dict:
    return {"bindingId": "c3", "hostname": host(3), "tunnelName": tunnel_name(3), "endpoint": f"https://{host(3)}/mcp",
            "localTarget": "http://127.0.0.1:3014/mcp", "placement": "host", "scope": "user"}


def conn_host() -> dict:
    origin = (f"install -d {ORIGIN_DIR} && printf '<p>{MARKER}</p>\\n' > {ORIGIN_DIR}/index.html && "
              f"systemd-run --quiet --collect --unit=e2e-conn-origin --property=Restart=no "
              f"python3 -m http.server {ORIGIN_PORT} --bind 127.0.0.1 --directory {ORIGIN_DIR} && "
              f"for i in $(seq 40); do curl -fsS http://127.0.0.1:{ORIGIN_PORT}/ && break; sleep 0.25; done")
    steps = setup() + [{"id": "origin", "guest": origin}]
    reqs = [setup_requirement()]
    state = " ".join(f"--state {s}" for s in STATE)
    for n, scope, owner in HOST_TUNNELS:
        args = host_args(n, scope)
        steps += [
            *task(f"up{n}", "ensure_cloudflared_tunnel", args),
            fetch(f"page{n}", f"https://{host(n)}/", [200], [f"up{n}"]),
            {"id": f"conn{n}", "guest": f"{CP} host --unit {args['serviceName']} --scope {scope} {state}",
             "confirms": [f"up{n}"]},
        ]
        reqs.append(req(SPEC, "A Cloudflare connector reads its run token from a private file",
                        res(f"up{n}", "isError", equals=False),
                        res(f"up{n}", "structuredContent.hostname", matches=f"^e2e-c{n}-.*\\.opute\\.io$"),
                        res(f"up{n}", "structuredContent.runToken", equals="[redacted]"),
                        res(f"up{n}", "content[0].text", contains='"runToken":"[redacted]"'),
                        a(f"page{n}", "response.status", equals=200), a(f"page{n}", "response.tlsVerified", equals=True),
                        a(f"page{n}", "response.body", contains=MARKER),
                        *connector_assertions(f"conn{n}", owner), a(f"conn{n}", "json.stateHits", equals=[]),
                        scenario=f"A host-placed connector in {scope} scope carries traffic from {host(n)} to its "
                                 f"origin; its unit's ExecStart names --token-file and a 0600 file owned by "
                                 f"{owner}, and no unit, argv, environment, journal or state file holds the token"))
    # system scope: the provider mints the tunnel, then cannot install its connector (finding K6)
    sys_args = host_args(2, "system")
    steps += [*task("up2", "ensure_cloudflared_tunnel", sys_args),
              {"id": "conn2", "guest": f"{CP} host --unit {sys_args['serviceName']} --scope system",
               "confirms": ["up2"]},
              # the failed call unpublished the tunnel and CNAME it minted
              *gone("rolled2", 2, ["up2"]),
              call("rolledStatus2", "get_cloudflare_tunnel_status", sys_args)]
    reqs.append(req(SPEC, "A Cloudflare connector reads its run token from a private file",
                    res("up2", "isError", equals=True),
                    res("up2", "content[0].text", contains="ensure_host_artifact failed"),
                    res("up2", "content[0].text", contains="path must be beneath the current user's home directory"),
                    a("conn2", "json.unitPresent", equals=False),
                    *gone_assertions("rolled2", "rolledStatus2"),
                    scenario="Host placement in system scope is refused before any connector is installed: "
                             "ensure_host_artifact takes no scope, so the connector binary cannot be placed outside "
                             "the agent user's home (finding K6); the provider unpublishes the tunnel and CNAME it "
                             "minted first"))
    # host placement with an endpoint: the provider hands the connector to ensure_public_mcp_tunnel
    ep = endpoint_args()
    steps += [
        *task("up3", "ensure_cloudflared_tunnel", ep),
        fetch("page3", f"https://{host(3)}/mcp", [401, 405], ["up3"]),
        {"id": "conn3", "guest": f"{CP} host --unit opute-cloudflared-c3.service --scope user {state}",
         "confirms": ["up3"]},
    ]
    reqs.append(req(TSPEC, "The public-MCP connector reads its token from its environment",
                    res("up3", "isError", equals=False),
                    res("up3", "structuredContent.runToken", equals="[redacted]"),
                    res("up3", "content[0].text", contains='"runToken":"[redacted]"'),
                    a("page3", "response.status", **{"in": [401, 405]}),
                    a("conn3", "json.tokenFileFlag", equals=False), a("conn3", "json.environmentFile", equals=True),
                    a("conn3", "json.execStart", contains="TUNNEL_TOKEN="),
                    a("conn3", "json.envFileKeys", equals=["OPUTE_CLOUDFLARED_TUNNEL_TOKEN"]),
                    a("conn3", "json.mode", equals="0o600"), a("conn3", "json.owner", equals="opute"),
                    a("conn3", "json.tokenLength", gte=100), a("conn3", "json.unitHolds", equals=False),
                    a("conn3", "json.connectorProcesses", gte=1), a("conn3", "json.argvHolds", equals=0),
                    a("conn3", "json.journalHolds", equals=False), a("conn3", "json.stateHits", equals=[]),
                    a("conn3", "json.active", equals="active"),
                    scenario="Host placement with an endpoint: the provider hands the connector to "
                             "ensure_public_mcp_tunnel, whose unit reads the run token from a 0600 EnvironmentFile "
                             "into TUNNEL_TOKEN, so the connector's environment holds it but no argv, unit, journal "
                             "or state file does; the public endpoint reaches the agent's /mcp, which refuses a "
                             "bare GET (finding K1: the spec says every provider connector uses --token-file)"))
    # teardown, through the provider
    for n, scope, _ in HOST_TUNNELS:
        steps += [*task(f"down{n}", "remove_host_exposure", host_args(n, scope)),
                  *gone(f"gone{n}", n, [f"down{n}"]),
                  call(f"status{n}", "get_cloudflare_tunnel_status", host_args(n, scope)),
                  {"id": f"files{n}", "guest": (
                      f"test ! -e {UNITS}/{host_args(n, scope)['serviceName']} && test ! -e "
                      f"/home/opute/.config/opute-cloudflare/opute-cloudflare-e2e-c{n}.token && echo gone"),
                   "confirms": [f"down{n}"]}]
    steps += [*task("down2", "remove_host_exposure", sys_args),
              *gone("gone2", 2, ["down2"]),
              call("status2", "get_cloudflare_tunnel_status", sys_args)]
    steps += [*task("down3", "remove_host_exposure", {**ep, "serviceName": "opute-cloudflared-c3.service"}),
              *gone("gone3", 3, ["down3"]),
              call("status3", "get_cloudflare_tunnel_status", ep),
              # finding K5: no published tool removes what ensure_public_mcp_tunnel installed
              {"id": "files3", "guest": (
                  "uid=$(id -u opute); runuser -u opute -- env XDG_RUNTIME_DIR=/run/user/$uid systemctl --user "
                  "is-active opute-cloudflared-c3.service; test -e /home/opute/.config/systemd/user/"
                  "opute-cloudflared-c3.service && echo unit; test -e /home/opute/.config/opute/tunnels/c3.env && "
                  "echo env-file; true"), "confirms": ["down3"]}]
    steps += [leaks(), *teardown_provider()]
    reqs.append(req(SPEC, "A Cloudflare connector reads its run token from a private file",
                    *[s for n, _, _ in HOST_TUNNELS for s in (res(f"down{n}", "isError", equals=False),
                                                             *gone_assertions(f"gone{n}", f"status{n}"),
                                                             a(f"files{n}", "stdout", equals="gone\n"))],
                    res("down2", "isError", equals=False), *gone_assertions("gone2", "status2"),
                    res("down3", "isError", equals=False), *gone_assertions("gone3", "status3"),
                    a("files3", "stdout", matches="env-file\n$"),
                    *leak_assertions(), *teardown_assertions(),
                    scenario="Teardown through the provider removes each tunnel and its CNAME, and the user-scope "
                             "connector's unit and token file; the endpoint path's env file stays (finding K5: no "
                             "published tool removes it; the tunnel it names is gone); no file under the agent's "
                             "home but the owner's file, and no journal line, holds the API token"))
    cleanup = [*revive(), *[s for n, scope, _ in HOST_TUNNELS for s in task(f"cleanDown{n}", "remove_host_exposure", host_args(n, scope))],
               *task("cleanDown2", "remove_host_exposure", sys_args),
               *task("cleanDown3", "remove_host_exposure", {**ep, "serviceName": "opute-cloudflared-c3.service"}),
               clean_setup("runuser -u opute -- env XDG_RUNTIME_DIR=/run/user/$(id -u opute) systemctl --user "
                           "disable --now opute-cloudflared-c3.service 2>/dev/null; rm -f "
                           f"{UNITS}/opute-cloudflared-c3.service; " + LEFT_CLEAN)]
    return base.journey(
        "conn.host",
        "Host-placed Cloudflare connectors on the live account: the Cloudflare provider creates a dedicated tunnel "
        "and CNAME for e2e-c1 (user scope), e2e-c2 (system scope, refused: K6) and e2e-c3 (with an endpoint, "
        "handed to ensure_public_mcp_tunnel); the host fetches each through Cloudflare; the probe reads each "
        "connector's unit and token file; teardown through the provider removes tunnels and CNAMEs.",
        {"agent": base.AGENT.replace(base.RUST_VERSION, VERSION),
         "provider": "the release's Cloudflare provider executable, started as a user unit by typed calls",
         "hostnames": "e2e-c1/2/3-<run>.opute.io, CNAMEs the provider creates in the owner's opute.io zone and removes",
         "files": FILES},
        reqs, steps, cleanup, allow=EFFECTS + ORIGIN_EFFECTS + LEFT, optional=OPTIONAL, minutes=25, gate=GATE)


# --- conn.container ----------------------------------------------------------------------------

CONTAINER = "e2e-c4"
# what a guest's launch leaves until the snapshot is restored: the cached image and the kernel modules it loaded
CONTAINER_PERSIST = [IMAGE_VOLUME, "incus/storage/default/used_by", "modules/veth"]
VM_PERSIST = [VM_IMAGE_VOLUME, "incus/storage/default/used_by", "modules/tap", "modules/vhost_net"]
ARTIFACT = {"artifactUri": "https://github.com/cloudflare/cloudflared/releases/download/2026.8.2/cloudflared-linux-amd64",
            "artifactSha256": "fcfb02b575a52ca1af2e3267af4e1517bcdeb30ac48c834c69abaed3c0576ad2"}


def container_args() -> dict:
    return {"bindingId": "c4", "hostname": host(4), "tunnelName": tunnel_name(4),
            "localTarget": f"http://127.0.0.1:{ORIGIN_PORT}", "placement": "container",
            "targetUri": f"container:local:{CONTAINER}", "image": "parity-noble", **ARTIFACT,
            "manageHostConnector": True, "serviceName": "opute-cloudflare-e2e-c4.service"}


def guest_origin(id_: str, uri: str, body: str) -> dict:
    """A static page on the guest's loopback, as a transient unit (the connector there reaches it)."""
    script = (f"mkdir -p /srv/e2e-origin && printf '%s\\n' '{body}' > /srv/e2e-origin/index.html && "
              f"systemd-run --quiet --unit=e2e-conn-origin python3 -m http.server {ORIGIN_PORT} --bind 127.0.0.1 "
              "--directory /srv/e2e-origin && echo started")
    return call(id_, "run_instance_command", {"uri": uri, "command": "sh", "args": ["-c", script]})


def conn_container() -> dict:
    args, uri = container_args(), f"container:local:{CONTAINER}"
    steps = setup() + [
        # the provider provisions the container, installs cloudflared in it and starts its unit
        *task("up4", "ensure_cloudflared_tunnel", args, timeout=900),
        guest_origin("origin4", uri, f"<p>{MARKER} c4</p>"),
        fetch("page4", f"https://{host(4)}/", [200], ["up4", "origin4"]),
        {"id": "conn4", "guest": f"{CP} guest --instance {CONTAINER} --unit opute-cloudflare-tunnel.service",
         "confirms": ["up4"]},
        *task("down4", "remove_host_exposure", args),
        *gone("gone4", 4, ["down4"]),
        call("status4", "get_cloudflare_tunnel_status", args),
        # m38 (K3, fixed): teardown stops and removes the connector the provider put in the container
        {"id": "left4", "guest": f"incus exec {CONTAINER} -- sh -c 'test -e /etc/opute-cloudflare/tunnel-token && "
                                 "echo token-file; test -e /etc/systemd/system/opute-cloudflare-tunnel.service && "
                                 "echo unit; true'", "confirms": ["down4"]},
        *task("delete4", "delete_vm", {"uri": uri}),
        guest_gone("guest4", [CONTAINER], ["delete4"]),
        leaks(), *teardown_provider()]
    reqs = [setup_requirement(),
            req(SPEC, "A Cloudflare connector reads its run token from a private file",
                res("up4", "isError", equals=False),
                res("up4", "structuredContent.runToken", equals="[redacted]"),
                res("up4", "content[0].text", contains='"runToken":"[redacted]"'),
                direct("origin4", "structuredContent.exitCode", equals=0),
                a("page4", "response.status", equals=200), a("page4", "response.tlsVerified", equals=True),
                a("page4", "response.body", contains=f"{MARKER} c4"),
                a("conn4", "json.unitPresent", equals=True), a("conn4", "json.tokenFile",
                                                               equals="/etc/opute-cloudflare/tunnel-token"),
                a("conn4", "json.dirMode", equals="0o700"), *connector_assertions("conn4", "root"),
                a("conn4", "json.hostJournalHolds", equals=False),
                scenario=f"A container-placed connector: the provider provisions {CONTAINER}, installs the pinned "
                         "cloudflared and a unit whose ExecStart names --token-file and a 0600 root-owned file; "
                         "traffic reaches the container's origin, and no unit, argv, environment or journal in the "
                         "container or on the host holds the token"),
            req(SPEC, "A Cloudflare connector reads its run token from a private file",
                res("down4", "isError", equals=False), *gone_assertions("gone4", "status4"),
                a("left4", "stdout", equals=""),
                res("delete4", "isError", equals=False), a("guest4", "stdout", equals="0\n"),
                *leak_assertions(), *teardown_assertions(),
                scenario="Teardown: remove_host_exposure stops and removes the container's connector unit and "
                         "token file, then the tunnel and its CNAME (K3, fixed: Cloudflare refuses to delete a "
                         "tunnel with live connections); the container is then deleted")]
    cleanup = [*revive(), *task("cleanDown4", "remove_host_exposure", args),
               *task("cleanDelete4", "delete_vm", {"uri": uri}), clean_setup()]
    return base.journey(
        "conn.container",
        "A container-placed Cloudflare connector on the live account: the Cloudflare provider creates a dedicated "
        "tunnel and CNAME for e2e-c4, provisions a container and installs the connector in it; the host fetches "
        "the container's origin through Cloudflare; the probe reads the connector's unit and token file in the "
        "container; teardown removes the tunnel and CNAME, and the container is deleted.",
        {"agent": base.AGENT.replace(base.RUST_VERSION, VERSION),
         "provider": "the release's Cloudflare provider executable, started as a user unit by typed calls",
         "connector": "cloudflared 2026.8.2, downloaded in the container and checked against its sha256",
         "hostnames": "e2e-c4-<run>.opute.io, a CNAME the provider creates in the owner's opute.io zone and removes",
         "files": FILES},
        reqs, steps, cleanup, allow=EFFECTS + CONTAINER_PERSIST, persist=CONTAINER_PERSIST, optional=OPTIONAL,
        minutes=25, gate=GATE)


# --- conn.ha -----------------------------------------------------------------------------------

HA_VMS = ["e2e-c6a", "e2e-c6b"]
# the provider's pinned recipe that activates mesh-runtime, mesh-membership and public-ingress
HA_ACTIVATE = "cloudflare-activate.yaml"
HA_UNIT = "opute-cloudflare-mesh-ha-{tunnel}.service"


def ha_origin(id_: str, name: str) -> dict:
    """A TLS stand-in for a K3s API server on 6443: `GET /version` answers 200 with the VM's name."""
    script = ("set -e; mkdir -p /srv/e2e-ha && cd /srv/e2e-ha && "
              "openssl req -x509 -newkey rsa:2048 -nodes -subj /CN=e2e -days 1 -keyout key.pem -out cert.pem "
              f"2>/dev/null && printf '%s\\n' '{MARKER} {name}' > version && "
              "systemd-run --quiet --unit=e2e-ha-origin --working-directory=/srv/e2e-ha openssl s_server -quiet "
              "-accept 6443 -cert cert.pem -key key.pem -WWW && "
              "for i in $(seq 40); do curl -ksf https://127.0.0.1:6443/version && break; sleep 0.25; done")
    return call(id_, "run_instance_command", {"uri": f"vm:local:{name}", "command": "sh", "args": ["-c", script]})


def ha_args() -> dict:
    return {"targetUri": f"vm:local:{HA_VMS[0]}", "peerTargetUris": [f"vm:local:{HA_VMS[1]}"],
            "membershipRef": "e2e-unused", "hostname": host(6), "tunnelName": tunnel_name(6)}


def ha_down_args() -> dict:
    """The dedicated tunnel's typed teardown, by hostname and tunnel name (finding K4: no published tool removes
    an HA endpoint); its host-unit calls name a unit that does not exist."""
    return {"bindingId": "c6", "hostname": host(6), "tunnelName": tunnel_name(6), "placement": "host",
            "localTarget": "https://127.0.0.1:6443", "serviceName": "opute-cloudflare-e2e-c6.service"}


def conn_ha() -> dict:
    unit_name = HA_UNIT.format(tunnel=tunnel_name(6))
    steps = setup(HA_ACTIVATE)
    for i, name in enumerate(HA_VMS):
        steps += [*task(f"vm{i}", "provision_vm", {"name": name, "instanceType": "virtual-machine",
                                                    "image": "parity-noble-vm", "cpus": 1, "memory": "1GiB",
                                                    "disk": "10GiB"}, timeout=900),
                  call(f"ready{i}", "get_vm_info", {"uri": f"vm:local:{name}"},
                       until={"path": "response.body.result.structuredContent.agentReady", "in": [True]},
                       timeout=300, interval=5),
                  ha_origin(f"origin{i}", name),
                  {"id": f"served{i}", "confirms": [f"vm{i}", f"origin{i}"], "guest": (
                      f"incus list {name} -c s -f csv; incus exec {name} -- curl -ks https://127.0.0.1:6443/version")}]
    steps += [
        *task("up6", "opute.capability.public-ingress.ensure", ha_args(), timeout=900),
        fetch("page6", f"https://{host(6)}/version", [200], ["up6"]),
        *[{"id": f"conn6{i}", "guest": f"{CP} guest --instance {name} --unit {unit_name}", "confirms": ["up6"]}
          for i, name in enumerate(HA_VMS)],
        # no published tool stops the VMs' connectors (K4), and Cloudflare keeps a connected tunnel: the VMs go first
        *[s for i, name in enumerate(HA_VMS) for s in task(f"delete{i}", "delete_vm", {"uri": f"vm:local:{name}"})],
        guest_gone("guests6", HA_VMS, ["delete0", "delete1"]),
        *tunneling_reload("ha"),
        {"id": "haCatalog", "mcp": "tools/list"},
        *task("down6", "remove_host_exposure", ha_down_args()),
        *gone("gone6", 6, ["down6"]),
        call("status6", "get_cloudflare_tunnel_status", ha_down_args()),
        leaks(), *teardown_provider()]
    origin_asserts = [x for i in range(len(HA_VMS)) for x in (
        res(f"vm{i}", "isError", equals=False), direct(f"ready{i}", "structuredContent.agentReady", equals=True),
        direct(f"origin{i}", "structuredContent.exitCode", equals=0),
        direct(f"origin{i}", "structuredContent.stdout", contains=f"{MARKER} {HA_VMS[i]}"),
        a(f"served{i}", "stdout", equals=f"RUNNING\n{MARKER} {HA_VMS[i]}\n"))]
    reqs = [setup_requirement(HA_ACTIVATE),
            req(SPEC, "A Cloudflare connector reads its run token from a private file",
                *origin_asserts,
                res("up6", "isError", equals=False),
                res("up6", "structuredContent.targetCount", equals=2),
                res("up6", "structuredContent.statusCode", equals=200),
                a("page6", "response.status", equals=200), a("page6", "response.tlsVerified", equals=True),
                a("page6", "response.body", matches=f"{MARKER} e2e-c6[ab]"),
                *[x for i in range(len(HA_VMS)) for x in (
                    a(f"conn6{i}", "json.unitPresent", equals=True),
                    a(f"conn6{i}", "json.tokenFile", matches="^/etc/opute-cloudflare/opute-cloudflare-mesh-ha-e2e-c6-.*\\.token$"),
                    a(f"conn6{i}", "json.dirMode", equals="0o700"), *connector_assertions(f"conn6{i}", "root"),
                    a(f"conn6{i}", "json.hostJournalHolds", equals=False))],
                scenario="An HA endpoint over two VMs: the provider stages the pinned cloudflared in each and "
                         "installs a unit whose ExecStart names --token-file and a 0600 root-owned file; the host "
                         "reaches a VM's 6443 stand-in through Cloudflare, and no unit, argv, environment or journal "
                         "in either VM or on the host holds the token"),
            req(SPEC, "A Cloudflare connector reads its run token from a private file",
                direct("haTunnelAct", "isError", **{"in": [False, "<absent>"]}),
                direct("haReload", "isError", **{"in": [False, "<absent>"]}), a("haListed", "json.listed", equals=True),
                res("down6", "isError", equals=False), *gone_assertions("gone6", "status6"),
                res("delete0", "isError", equals=False), res("delete1", "isError", equals=False),
                a("guests6", "stdout", equals="0\n"), *leak_assertions(), *teardown_assertions(),
                scenario="Teardown: deleting the VMs removes their connectors, and the dedicated tunnel's teardown, "
                         "under the tunneling activation, then removes the HA tunnel and its CNAME (finding K4: no "
                         "published tool removes an HA endpoint or stops its connectors)")]
    cleanup = [*[s for i, name in enumerate(HA_VMS) for s in task(f"cleanDelete{i}", "delete_vm",
                                                                    {"uri": f"vm:local:{name}"})],
               *revive(), *tunneling_reload("clean"), *task("cleanDown6", "remove_host_exposure", ha_down_args()),
               clean_setup()]
    return base.journey(
        "conn.ha",
        "An HA public-ingress endpoint on the live account: two VMs serve a TLS stand-in for a K3s API on 6443; "
        "opute.capability.public-ingress.ensure creates a dedicated tunnel and CNAME for e2e-c6 and installs a "
        "connector in each VM; the host fetches /version through Cloudflare; the probe reads each connector's unit "
        "and token file; the tunnel's teardown removes the tunnel and CNAME, and the VMs are deleted.",
        {"agent": base.AGENT.replace(base.RUST_VERSION, VERSION),
         "provider": "the release's Cloudflare provider executable, started as a user unit by typed calls",
         "connector": "the provider's pinned cloudflared, downloaded by the provider and staged in each VM",
         "hostnames": "e2e-c6-<run>.opute.io, a CNAME the provider creates in the owner's opute.io zone and removes",
         "files": FILES},
        reqs, steps, cleanup, allow=EFFECTS + VM_PERSIST + [f"files/{TUNNEL_ACT}"], persist=VM_PERSIST,
        optional=OPTIONAL,
        minutes=25, gate=GATE)


# --- conn.kubernetes ---------------------------------------------------------------------------

def archived(spec: str) -> str:
    """A change m36 archived, cited at its openspec/specs path."""
    parts = spec.split("/")
    return f"openspec/specs/{parts[2]}/spec.md" if parts[1] == "changes" else spec


def conn_kubernetes() -> dict:
    """e2e-7's public site with the hostname e2e-c5-<run>: the Cloudflare provider's Kubernetes connector, in the
    K3s cluster the recipe brings up, probed while it serves."""
    patched = {"REL": REL, "HOST": host(5), "TUNNEL": tunnel_name(5), "DOH": DOH + host(5),
               "TUNNEL_ARGS": {**e7.TUNNEL_ARGS, "hostname": host(5), "tunnelName": tunnel_name(5)}}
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
        f"{CP} pod --instance {e7.NAME} --namespace cloudflare-connector --deployment cloudflared")}]
    steps.insert(next(i for i, step in enumerate(steps) if step["id"] == "leakCopy") + 1,
                 {"id": "probeCopy", "copy": "connprobe", "to": "/opt/opute-e2e/guest/connprobe.py"})
    for r in reqs:
        r["spec"] = archived(r["spec"])
    reqs.append(req(SPEC, "A Cloudflare connector reads its run token from a private file",
                    a("conn5", "json.deploymentPresent", equals=True), a("conn5", "json.tokenFileFlag", equals=True),
                    a("conn5", "json.tokenFile", exists=True), a("conn5", "json.secretName", equals="cloudflared-token"),
                    a("conn5", "json.readOnlyMount", equals=True), a("conn5", "json.envFromSecret", equals=False),
                    a("conn5", "json.defaultMode", equals="0o444"),
                    a("conn5", "json.tokenLength", gte=100), a("conn5", "json.specHolds", equals=False),
                    a("conn5", "json.podsHold", equals=False), a("conn5", "json.readyReplicas", equals="1"),
                    a("conn5", "json.connectorProcesses", gte=1), a("conn5", "json.readsTokenFile", equals=True),
                    a("conn5", "json.argvHolds", equals=0), a("conn5", "json.environHolds", equals=0),
                    a("conn5", "json.journalHolds", equals=False), a("conn5", "json.hostJournalHolds", equals=False),
                    scenario="A Kubernetes connector: the Deployment's container reads --token-file from a read-only "
                             "Secret volume; neither the Deployment, the pods, any process's argv or environment in "
                             "the guest, nor a journal holds the token. The volume's defaultMode is 0444, not the "
                             "spec's 0600 (finding K2)"))
    cleanup.append({"id": "cleanProbe", "guest": "rm -f /opt/opute-e2e/guest/connprobe.py"})
    inputs = {**e7.INPUTS, "agent": base.AGENT.replace(base.RUST_VERSION, VERSION),
              "hostname": f"{host(5)}, a CNAME the Cloudflare provider creates in the owner's opute.io zone and removes",
              "files": {**e7.FILES, "connprobe": FILES["connprobe"], **CANDIDATE_FILES}}
    return base.journey(
        "conn.kubernetes",
        "A Kubernetes-placed Cloudflare connector on the live account: e2e-7's public site recipe with the hostname "
        "e2e-c5-<run>; while the site serves, the probe reads the cloudflared Deployment, its Secret volume and the "
        "connector's processes in the guest; the teardown recipe removes the CNAME, the tunnel and the guest.",
        inputs, reqs, steps, cleanup, allow=e7.EFFECTS + e7.PERSIST, persist=e7.PERSIST, minutes=30, gate=GATE,
        optional=e7.OPTIONAL)


JOURNEYS = [conn_host, conn_container, conn_ha, conn_kubernetes]


def render() -> dict[str, str]:
    return {f"{j['id']}.json": json.dumps(j, indent=1) + "\n" for j in (make() for make in JOURNEYS)}


if __name__ == "__main__":
    for name, text in render().items():
        (HERE / name).write_text(text)
        print(name)
