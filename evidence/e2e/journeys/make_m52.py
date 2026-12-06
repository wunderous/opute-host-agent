#!/usr/bin/env python3
"""Write the launcher service journey (m52, D68) as JSON.

  E2E_M52_LAUNCHER=<launcher .tgz> python3 evidence/e2e/journeys/make_m52.py

A newcomer on the dev VM, a fresh user who logs in over SSH, starts the agent in the background with the published
0.7.4 launcher: a process in the login's session. The launcher under test (E2E_M52_LAUNCHER, default the packed
0.7.5 candidate in .parity/m52) starts it again: the agent moves into the user service opute-host-agent.service.
Once the newcomer lingers, the agent outlives the login that started it, and after a reboot it serves again with
the same identity before anyone logs in. `stop` removes the service and its settings file. Run with the published
0.7.4 launcher as E2E_M52_LAUNCHER, it fails: the agent stays a process of the login.

Both launchers run the v0.7.4 release binary (OPUTE_HOST_AGENT_BINARY): 0.7.5 changes only the launcher, and its
release files do not exist before it is published. The agent listens on 3214, so the VM's own agent keeps 3014.
"""
from __future__ import annotations

import os
import shlex

import make_e2e1 as base
import make_e2e4a as e4
from make_e2e1 import HERE, a, inp, ok, req
from make_e2e3a import call, direct

SPEC = "openspec/specs/launcher-service/spec.md"
GOAL = ".agents/goals/m52-launcher-service.md"
LAUNCHER = os.environ.get("E2E_M52_LAUNCHER", "${PARITY}/m52/opute-host-agent-0.7.5.tgz")
OLD = "${PARITY}/m52/opute-host-agent-0.7.4.tgz"  # `npm pack @opute/host-agent@0.7.4`, the published launcher
BINARY = "${PARITY}/e2e/release/rust-0.7.4-rc1/host-agent-linux-x64"  # the published v0.7.4 x64 binary

U, H = "newcomer", "/home/newcomer"
UID = 1002  # the first user after the snapshot's ubuntu (1000) and opute (1001)
QS = "/opt/opute-e2e/guest/svc"
NODE = "/opt/opute-e2e/node"
KIT = "/opt/opute-e2e/m52"
PORT = 3214
ON = {"port": PORT, "auth": "secret:svc"}
SSH = (f"ssh -i {QS}/id -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile={QS}/known_hosts "
       f"-o LogLevel=ERROR {U}@127.0.0.1")
UNIT = f"{H}/.config/systemd/user/opute-host-agent.service"
SETTINGS = f"{H}/.config/opute/launcher/agent.env"
PID = f"ss -ltnpH 'sport = :{PORT}' | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2"
SERVICE_CGROUP = rf"^0::/user\.slice/user-{UID}\.slice/user@{UID}\.service/(app\.slice/)?opute-host-agent\.service\n"
HEX16 = "^local-[0-9a-f]{16}$"


def login(script: str, shell: bool = True) -> str:
    """One SSH login as the newcomer; Node is on PATH as an installed Node would be, and `shell` re-reads the
    exports the first start made, as a user's own shell keeps them."""
    pre = f"export PATH={NODE}/bin:$PATH; " + (". ~/.svc-shell; " if shell else "")
    return f"{SSH} {shlex.quote(pre + script)}"


def launcher(tgz: str, command: str) -> str:
    return f"npx -y --package={tgz} opute-host-agent {command}"


FIRST = ('export OPUTE_REMOTE_AGENT_ID="local-$(openssl rand -hex 8)"\n'
         'export MCP_AUTH_TOKEN="${SECRET:svc}"\n'
         f"export HOST_MCP_PORT={PORT} OPUTE_HOST_AGENT_BINARY={KIT}/host-agent\n"
         "(umask 077; export -p | grep -E ' (OPUTE_REMOTE_AGENT_ID|MCP_AUTH_TOKEN|HOST_MCP_PORT|"
         "OPUTE_HOST_AGENT_BINARY)=' > ~/.svc-shell)\n"
         + launcher(f"{KIT}/old.tgz", "start --background --allow-mutations"))
CGROUP = f"pid=$({PID}); cat /proc/$pid/cgroup; stat -c %U /proc/$pid"
SESSIONS = f"loginctl list-sessions --no-legend | awk '$3 == \"{U}\"' | wc -l"
HEALTH = (f"for i in $(seq 120); do curl -fsS http://127.0.0.1:{PORT}/health && exit 0; sleep 1; done; "
          "echo no health; exit 1")


def service() -> dict:
    steps = base.TOOL_STEPS + [
        {"id": "nodeCopy", "copy": "node", "to": "/opt/opute-e2e/node.tar.xz"},
        {"id": "node", "guest": f"mkdir -p {NODE} && tar -xJf /opt/opute-e2e/node.tar.xz -C {NODE} "
                                f"--strip-components=1 && rm /opt/opute-e2e/node.tar.xz && {NODE}/bin/node --version"},
        {"id": "binaryCopy", "copy": "binary", "to": f"{KIT}/host-agent", "mode": "0755"},
        {"id": "oldCopy", "copy": "old", "to": f"{KIT}/old.tgz", "mode": "0644"},
        {"id": "launcherCopy", "copy": "launcher", "to": f"{KIT}/launcher.tgz", "mode": "0644"},
        # the newcomer: a fresh user who logs in over SSH, without sudo
        {"id": "user", "guest": (
            f"useradd -m -s /bin/bash {U} && install -d -m 0700 {QS} && ssh-keygen -q -t ed25519 -N '' -f {QS}/id && "
            f"install -d -o {U} -g {U} -m 0700 {H}/.ssh && install -o {U} -g {U} -m 0600 {QS}/id.pub "
            f"{H}/.ssh/authorized_keys && id -u {U}")},
        # one held login keeps the user manager up, as the user's own terminal would
        {"id": "session", "guest": (
            f"systemd-run --unit=e2e-svc-session --collect {SSH} 'exec sleep 1700' && "
            f"for i in $(seq 120); do [ -S /run/user/{UID}/bus ] && [ \"$(loginctl show-user {U} -p State "
            f"--value)\" = active ] && break; sleep 0.25; done; "
            f"loginctl show-user {U} -p State -p Linger --value; test -S /run/user/{UID}/bus && echo bus")},
        # 0.7.4: the agent is a process of the login that started it
        {"id": "old", "guest": login(FIRST, shell=False), "timeout": 300},
        {"id": "oldCgroup", "guest": f"{CGROUP}; {PID} > {QS}/old.pid"},
        {"id": "health0", "health": True, "port": PORT},
        # the launcher under test, started again from a login
        {"id": "start", "guest": login(launcher(f"{KIT}/launcher.tgz", "start --background --allow-mutations")),
         "timeout": 300},
        {"id": "oldGone", "guest": f"kill -0 $(cat {QS}/old.pid) 2>/dev/null && echo alive || echo gone",
         "confirms": ["start"]},
        {"id": "cgroup", "guest": CGROUP, "confirms": ["start"]},
        {"id": "files", "guest": (f"stat -c '%a %U %n' {UNIT} {H}/.config/opute/launcher {SETTINGS}; "
                                  f"grep -c '^MCP_AUTH_TOKEN=' {SETTINGS}; grep -c '^HOME=' {SETTINGS}; "
                                  f"head -1 {UNIT}; grep -E '^(Restart|WantedBy)=' {UNIT}; true"),
         "confirms": ["start"]},
        {"id": "status", "guest": login(launcher(f"{KIT}/launcher.tgz", "status"))},
        # the newcomer lingers, then logs out: the agent keeps serving with no session at all
        {"id": "linger", "guest": login(f"loginctl enable-linger; loginctl show-user {U} -p Linger --value")},
        {"id": "statusLinger", "guest": login(launcher(f"{KIT}/launcher.tgz", "status"))},
        # a logout ends the session's processes: its scope is stopped, since the held login's sleep would keep it
        # closing, and logind's terminate-session does nothing to a closing session; the agent survives only if it
        # is not one of them
        {"id": "logout", "guest": (
            "systemctl stop e2e-svc-session.service; "
            f"for s in $(loginctl list-sessions --no-legend | awk '$3 == \"{U}\" {{print $1}}'); do "
            "systemctl stop session-$s.scope; done; "
            f"for i in $(seq 120); do [ \"$({SESSIONS})\" = 0 ] && break; sleep 0.25; done; {SESSIONS}; "
            f"loginctl show-user {U} -p State --value")},
        {"id": "afterLogout", "health": True, "port": PORT},
        # a reboot: the user manager of a lingering user starts the service before anyone logs in
        {"id": "boot", "reboot": True},
        {"id": "sessionsAtBoot", "guest": SESSIONS},
        {"id": "afterBoot", "guest": HEALTH, "timeout": 200},
        {"id": "bootCgroup", "guest": CGROUP},
        base.mcp("bootList", "tools/list", **ON),
        call("bootInfo", "get_host_info", {}, ON),
        # stop removes the service and its settings file
        {"id": "stop", "guest": login(launcher(f"{KIT}/launcher.tgz", "stop"))},
        {"id": "stopped", "guest": (f"curl -s -o /dev/null -w '%{{http_code}}\\n' http://127.0.0.1:{PORT}/health; "
                                    f"test -e {UNIT} && echo unit || echo nounit; "
                                    f"test -e {SETTINGS} && echo settings || echo nosettings"),
         "confirms": ["stop"]},
    ]
    up = SERVICE_CGROUP + f"{U}\n$"
    reqs = [
        req(SPEC, "An earlier launcher's daemon moves into the service",
            ok("old"), a("old", "stdout", contains=f"http://127.0.0.1:{PORT}/mcp"),
            a("oldCgroup", "stdout", matches=rf"^0::/user\.slice/user-{UID}\.slice/session-[0-9]+\.scope\n{U}\n"),
            a("health0", "response.body.agentId", matches=HEX16),
            ok("start"), a("start", "stderr", contains="it now runs as opute-host-agent.service"),
            a("oldGone", "stdout", equals="gone\n"),
            scenario="A 0.7.4 launcher's background daemon is a process of the newcomer's login; the launcher "
                     "under test, run from a login, stops it, and the agent serves from the service"),
        req(SPEC, "A background start runs the agent as a systemd user service",
            a("session", "stdout", equals="active\nno\nbus\n"),
            a("start", "stdout", contains=f"http://127.0.0.1:{PORT}/mcp"),
            a("cgroup", "stdout", matches=up),
            a("files", "stdout", contains="# Written by @opute/host-agent"),
            a("files", "stdout", contains="Restart=on-failure\nWantedBy=default.target\n"),
            a("status", "json.mode", equals="service"), a("status", "json.running", equals=True),
            a("status", "json.healthy", equals=True),
            scenario="The agent's process belongs to opute-host-agent.service under the newcomer's user manager, "
                     "not to the login that ran the launcher"),
        req(SPEC, "The service keeps the agent's settings in a private file",
            a("files", "stdout", matches=(
                f"^644 {U} {UNIT}\n700 {U} {H}/.config/opute/launcher\n600 {U} {SETTINGS}\n1\n0\n")),
            scenario="The settings file is 0600 in a 0700 directory, holds the token, and no HOME"),
        req(SPEC, "Lingering stays the user's choice",
            a("start", "stderr", contains="loginctl enable-linger"),
            a("status", "json.startsAtBoot", equals=False),
            a("linger", "stdout", equals="yes\n"), a("statusLinger", "json.startsAtBoot", equals=True),
            scenario="Until the newcomer lingers, the launcher names loginctl enable-linger and status says the "
                     "agent does not start at boot; once the newcomer lingers, it does"),
        req(SPEC, "A background start runs the agent as a systemd user service",
            a("logout", "stdout", equals="0\nlingering\n"),
            a("afterLogout", "response.body.agentId", equalsStep={"step": "health0", "path": "response.body.agentId"}),
            a("sessionsAtBoot", "stdout", equals="0\n"),
            a("afterBoot", "json.agentId", equalsStep={"step": "health0", "path": "response.body.agentId"}),
            a("bootCgroup", "stdout", matches=up),
            a("bootList", "response.status", equals=200),
            direct("bootInfo", "isError", **{"in": [False, "<absent>"]}),
            direct("bootInfo", "structuredContent.uri", matches=":local-[0-9a-f]{16}$"),
            scenario="With every login of the newcomer closed, the agent answers with its identity; after a reboot, "
                     "before anyone logs in, the service serves again with the same identity and token"),
        req(SPEC, "Stop removes the service",
            ok("stop"), a("stop", "stderr", contains="stopped and removed opute-host-agent.service"),
            a("stopped", "stdout", equals="000\nnounit\nnosettings\n"),
            scenario="stop closes the listener and removes the unit and the settings file"),
    ]
    cleanup = [{"id": "cleanService", "guest": (
        f"loginctl disable-linger {U} 2>/dev/null; systemctl stop e2e-svc-session.service 2>/dev/null; "
        f"loginctl terminate-user {U} 2>/dev/null; pkill -KILL -u {U} 2>/dev/null; "
        f"systemctl stop user@{UID}.service 2>/dev/null; for i in $(seq 80); do pgrep -u {U} >/dev/null || "
        f"break; sleep 0.25; done; userdel -r {U}; rm -rf {QS} {NODE} {KIT} /tmp/node-compile-cache; true")}]
    # the lingering user's manager runs on after the steps; the held login and the reboot's transient unit are gone
    # by then (the login was stopped, and the reboot cleared both)
    dbus = f"processes//user.slice/user-{UID}.slice/user@{UID}.service/session.slice/dbus.service dbus-daemon"
    session = [*(f"processes//user.slice/user-{UID}.slice/{p}" for p in (
                   f"user@{UID}.service/init.scope (sd-pam)", f"user@{UID}.service/init.scope systemd")), dbus,
               f"mounts//run/user/{UID} tmpfs",
               f"system/units/user@{UID}.service", f"system/units/user-runtime-dir@{UID}.service",
               f"system/units/user-{UID}.slice", f"system/units/run-user-{UID}.mount"]
    allow = [f"files/{H}*", f"files/{NODE}*", f"files/{KIT}*", "files//tmp/node-compile-cache*",
             f"files//var/lib/systemd/linger/{U}",
             *(f"files//etc/{f}*" for f in ("passwd", "group", "shadow", "gshadow", "subuid", "subgid")),
             "linger", *session]
    persist = [*(f"files//etc/{f}-*" for f in ("passwd", "group", "shadow", "gshadow")),
               *(f"files//etc/{f}*" for f in ("subuid", "subgid")),
               f"system/units/user@{UID}.service", f"system/units/user-runtime-dir@{UID}.service",
               f"system/units/user-{UID}.slice"]
    files = {**base.TOOL_FILES, "node": inp("${PARITY}/setup/node-v22.14.0-linux-x64.tar.xz"),
             "binary": inp(BINARY), "old": inp(OLD), "launcher": inp(LAUNCHER)}
    return e4.journey(
        "m52.service", "e2e-launcher-service",
        "The launcher runs a background agent as a systemd user service (m52, D68): a newcomer's 0.7.4 daemon "
        "moves into opute-host-agent.service, which outlives the newcomer's logins once they linger, serves again "
        "after a reboot with the same identity and no login, and is removed by stop. Pass: every step holds with "
        "the launcher under test.",
        reqs, steps, cleanup, allow=allow, persist=persist, minutes=25,
        optional={dbus: "the user's bus starts on demand from a login; after the reboot no login started it"},
        inputs={"agent": "the v0.7.4 release binary, run by the published 0.7.4 launcher and then by the launcher "
                         "under test, as a newcomer on port 3214; the VM's own agent keeps 3014",
                "launcher": LAUNCHER, "files": files})


JOURNEYS = [service]


def render() -> dict[str, str]:
    import json
    return {f"{j['id']}.json": json.dumps(j, indent=1) + "\n" for j in (make() for make in JOURNEYS)}


if __name__ == "__main__":
    for name, text in render().items():
        (HERE / name).write_text(text)
        print(name)
