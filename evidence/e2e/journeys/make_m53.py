#!/usr/bin/env python3
"""Write the host setup journey (m53, D69) as JSON.

  E2E_M53_LAUNCHER=<launcher .tgz> E2E_M53_BINARY=<agent binary> python3 evidence/e2e/journeys/make_m53.py

A newcomer on the dev VM: a fresh user in the `sudo` group, whose sudo asks for a password, as on any Ubuntu
desktop, and who logs in over SSH and lingers. The launcher under test (E2E_M53_LAUNCHER, default the packed 0.8.0
candidate in .parity/m53) starts the agent under test (E2E_M53_BINARY, default the rust-0.8.0-rc1 x64 binary) in the
background with changes allowed: the user service opute-host-agent.service. The tools that need root are refused,
and each refusal names `npx @opute/host-agent setup`. The newcomer runs it once in a terminal (a pty) and types
the password once at sudo's prompt. With no logout, no reboot and no sudoers change, the running service creates a
VM and finds the image builder; `sudo -n` is still refused, and a rerun of setup succeeds. Run with the published
0.7.5 launcher and the published v0.7.4 binary, it fails: the refusals do not name setup, and there is no setup.

The snapshot's Incus (Zabbly 7.5) is installed and the newcomer is not in incus-admin; podman is not installed, so
setup installs it. The agent listens on 3214, so the VM's own agent keeps 3014.
"""
from __future__ import annotations

import os
import shlex

import make_e2e1 as base
import make_e2e4a as e4
from make_e2e1 import HERE, a, inp, ok, req
from make_e2e3a import call, direct, res, task

SPEC = "openspec/specs/host-setup/spec.md"
ACCESS = "openspec/specs/incus-access/spec.md"
GOAL = ".agents/goals/m53-host-setup.md"
LAUNCHER = os.environ.get("E2E_M53_LAUNCHER", "${PARITY}/m53/opute-host-agent-0.8.0.tgz")
BINARY = os.environ.get("E2E_M53_BINARY", "${PARITY}/e2e/release/rust-0.8.0-rc1/host-agent-linux-x64")

U, H = "newcomer", "/home/newcomer"
UID = 1002  # the first user after the snapshot's ubuntu (1000) and opute (1001)
QS = "/opt/opute-e2e/guest/setup"
NODE = "/opt/opute-e2e/node"
KIT = "/opt/opute-e2e/m53"
PORT = 3214
ON = {"port": PORT, "auth": "secret:svc"}
SSH = (f"ssh -i {QS}/id -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile={QS}/known_hosts "
       f"-o LogLevel=ERROR {U}@127.0.0.1")
SOCKET = "/var/lib/incus/unix.socket"
PID = f"ss -ltnpH 'sport = :{PORT}' | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2"
REMEDY = "npx @opute/host-agent setup"
SBX = {"name": "sandbox", "image": "parity-noble-vm", "cpus": 1, "memory": "1GiB", "disk": "10GiB"}

# A terminal: runs the command on a pty, as the user's own terminal would, and types the password (its stdin) at
# each sudo prompt. It prints what the terminal shows, then the number of prompts on stderr.
TYPER = r'''import os, pty, select, sys
password = sys.stdin.readline().rstrip("\n")
pid, fd = pty.fork()
if pid == 0:
    os.execvp(sys.argv[1], sys.argv[1:])
prompts, tail = 0, b""
while select.select([fd], [], [], 1200)[0]:
    try:
        data = os.read(fd, 4096)
    except OSError:
        break
    if not data:
        break
    sys.stdout.buffer.write(data)
    sys.stdout.flush()
    tail = (tail + data)[-200:]
    if b"password for" in tail:
        prompts, tail = prompts + 1, b""
        os.write(fd, password.encode() + b"\n")
status = os.waitpid(pid, 0)[1]
print(f"prompts={prompts}", file=sys.stderr)
sys.exit(os.waitstatus_to_exitcode(status))
'''
# the socket's access ACL as `user:UID:perm` lines, read as the kernel stores it (the VM has no getfacl)
ACL = ("python3 -c 'import os, struct\n"
       "try: b = os.getxattr(\"" + SOCKET + "\", \"system.posix_acl_access\")\n"
       "except OSError: b = b\"\"\n"
       "for i in range(4, len(b), 8):\n"
       "    tag, perm, uid = struct.unpack(\"<HHI\", b[i:i + 8])\n"
       "    if tag == 2: print(\"user:%d:%s%s\" % (uid, \"r\" if perm & 4 else \"-\", \"w\" if perm & 2 else \"-\"))'")
SUDOERS = "cat /etc/sudoers /etc/sudoers.d/* | sha256sum | cut -c1-64; ls /etc/sudoers.d | tr '\\n' ' '; echo"


def login(script: str, shell: bool = True) -> str:
    """One SSH login as the newcomer; Node is on PATH as an installed Node would be, and `shell` re-reads the
    exports the first start made, as a user's own shell keeps them."""
    pre = f"export PATH={NODE}/bin:$PATH; " + (". ~/.setup-shell; " if shell else "")
    return f"{SSH} {shlex.quote(pre + script)}"


def launcher(command: str) -> str:
    return f"npx -y --package={KIT}/launcher.tgz opute-host-agent {command}"


def terminal(command: str) -> str:
    """`command` in a terminal of a login, the newcomer typing the password at sudo's prompt."""
    return f"printf '%s\\n' '${{SECRET:pw}}' | " + login(f"python3 {KIT}/terminal.py {command}")


START = ('export OPUTE_REMOTE_AGENT_ID="local-$(openssl rand -hex 8)"\n'
         'export MCP_AUTH_TOKEN="${SECRET:svc}"\n'
         f"export HOST_MCP_PORT={PORT} OPUTE_HOST_AGENT_BINARY={KIT}/host-agent\n"
         "(umask 077; export -p | grep -E ' (OPUTE_REMOTE_AGENT_ID|MCP_AUTH_TOKEN|HOST_MCP_PORT|"
         "OPUTE_HOST_AGENT_BINARY)=' > ~/.setup-shell)\n"
         + launcher("start --background --allow-mutations"))
GROUP = f"gid=$(getent group incus-admin | cut -d: -f3); grep ^Groups: /proc/$({PID})/status | tr '\\t ' '\\n\\n' | grep -cx $gid"
SAME = (f"cat /proc/sys/kernel/random/boot_id; systemctl is-active e2e-setup-session.service; "
        f"loginctl show-user {U} -p State --value")


def setup() -> dict:
    steps = base.TOOL_STEPS + [
        {"id": "nodeCopy", "copy": "node", "to": "/opt/opute-e2e/node.tar.xz"},
        {"id": "node", "guest": f"mkdir -p {NODE} && tar -xJf /opt/opute-e2e/node.tar.xz -C {NODE} "
                                f"--strip-components=1 && rm /opt/opute-e2e/node.tar.xz && {NODE}/bin/node --version"},
        {"id": "binaryCopy", "copy": "binary", "to": f"{KIT}/host-agent", "mode": "0755"},
        {"id": "launcherCopy", "copy": "launcher", "to": f"{KIT}/launcher.tgz", "mode": "0644"},
        {"id": "terminal", "guest": f"cat > {KIT}/terminal.py <<'EOF'\n{TYPER}EOF\nchmod 0755 {KIT}/terminal.py && echo ok"},
        e4.PKGS_BEFORE,
        {"id": "sudoersBefore", "guest": SUDOERS},
        # the newcomer: a fresh user whose sudo asks for a password, as the sudo group's does on Ubuntu
        {"id": "user", "guest": (
            f"useradd -m -s /bin/bash -G sudo {U} && printf '%s\\n' '{U}:${{SECRET:pw}}' | chpasswd && "
            f"install -d -m 0700 {QS} && ssh-keygen -q -t ed25519 -N '' -f {QS}/id && "
            f"install -d -o {U} -g {U} -m 0700 {H}/.ssh && install -o {U} -g {U} -m 0600 {QS}/id.pub "
            f"{H}/.ssh/authorized_keys && id -u {U} && id -nG {U}")},
        # one held login keeps the user manager up, as the user's own terminal would
        {"id": "session", "guest": (
            f"systemd-run --unit=e2e-setup-session --collect {SSH} 'exec sleep 1700' && "
            f"for i in $(seq 120); do [ -S /run/user/{UID}/bus ] && [ \"$(loginctl show-user {U} -p State "
            f"--value)\" = active ] && break; sleep 0.25; done; "
            f"loginctl show-user {U} -p State --value; test -S /run/user/{UID}/bus && echo bus")},
        {"id": "linger", "guest": login("loginctl enable-linger; loginctl show-user $USER -p Linger --value", shell=False)},
        {"id": "sudoN", "guest": login("sudo -n true 2>&1; echo rc=$?", shell=False)},
        {"id": "start", "guest": login(START, shell=False), "timeout": 300},
        {"id": "status", "guest": login(launcher("status"))},
        {"id": "health0", "health": True, "port": PORT},
        base.mcp("list", "tools/list", **ON),
        # what needs root is refused, and each refusal names setup
        *task("virt", "install_virtualization_stack", {}, ON, timeout=600),
        *task("builder0", "ensure_oci_builder", {}, ON, timeout=600),
        *task("vm0", "create_vm", SBX, ON, timeout=600),
        {"id": "before", "guest": SAME},
        # setup in a terminal: the password typed once at sudo's prompt
        {"id": "setup", "guest": terminal(launcher("setup")), "timeout": 1500},
        {"id": "after", "guest": SAME, "confirms": ["setup"]},
        {"id": "groups", "guest": f"id -nG {U}", "confirms": ["setup"]},
        {"id": "acl", "guest": ACL, "confirms": ["setup"]},
        {"id": "agentGroup", "guest": GROUP, "confirms": ["setup"]},
        {"id": "podman", "guest": "command -v podman", "confirms": ["setup"]},
        {"id": "sudoAfter", "guest": login("sudo -n true 2>&1; echo rc=$?", shell=False), "confirms": ["setup"]},
        {"id": "sudoersAfter", "guest": SUDOERS, "confirms": ["setup"]},
        {"id": "status2", "guest": login(launcher("status"))},
        # the running service, with no logout: a VM and the image builder
        base.mcp("list2", "tools/list", **ON),
        *task("builder", "ensure_oci_builder", {}, ON, timeout=600),
        {"id": "podmanAgain", "guest": "command -v podman", "confirms": ["builder"]},
        *task("sandbox", "create_vm", SBX, ON, timeout=900,
              capture={"SBX": "response.body.result.result.structuredContent.uri"}),
        call("vms", "list_vms", {}, ON),
        {"id": "sandboxState", "guest": "incus list sandbox -c ns -f csv", "confirms": ["sandbox"]},
        *task("deleteSandbox", "delete_vm", {"uri": "${SBX}"}, ON, timeout=600),
        {"id": "sandboxGone", "guest": "incus list -c n -f csv | grep -c '^sandbox$'; true",
         "confirms": ["deleteSandbox"]},
        # a rerun is safe
        {"id": "again", "guest": terminal(launcher("setup")), "timeout": 1500},
        {"id": "aclAgain", "guest": ACL, "confirms": ["again"]},
        base.mcp("list3", "tools/list", **ON),
        call("vmsAgain", "list_vms", {}, ON),
        {"id": "stop", "guest": login(launcher("stop"))},
    ]
    remedy = f".*{REMEDY}"
    reqs = [
        req(SPEC, "A refused package step names setup",
            a("user", "stdout", equals=f"{UID}\n{U} sudo\n"), a("session", "stdout", equals="active\nbus\n"),
            a("linger", "stdout", equals="yes\n"),
            a("sudoN", "stdout", equals="sudo: a password is required\nrc=1\n"),
            ok("start"), a("start", "stdout", contains=f"http://127.0.0.1:{PORT}/mcp"),
            a("status", "json.mode", equals="service"), a("status", "json.healthy", equals=True),
            a("list", "response.status", equals=200),
            res("virt", "isError", equals=True),
            res("virt", "content[0].text", matches="sudo: a password is required" + remedy),
            res("builder0", "isError", equals=True),
            res("builder0", "content[0].text", matches="sudo: a password is required" + remedy),
            scenario="A lingering newcomer whose sudo asks for a password runs the agent as a service with changes "
                     "allowed; install_virtualization_stack and ensure_oci_builder are refused by sudo -n, and "
                     "each refusal names npx @opute/host-agent setup"),
        req(ACCESS, "A refused Incus socket names the remedy",
            res("vm0", "isError", equals=True),
            res("vm0", "content[0].text", matches=f"{U} is not in incus-admin: run `{REMEDY}` in a terminal"),
            scenario="create_vm is refused by the Incus socket, and the refusal names setup"),
        req(SPEC, "The launcher's setup command uses the user's own password",
            ok("setup"), a("setup", "stderr", equals="prompts=1\n"),
            a("setup", "stdout", contains=f"restarted opute-host-agent.service"),
            a("setup", "stdout", contains='"incusAdmin": "newcomer"'),
            a("after", "stdout", equalsStep={"step": "before", "path": "stdout"}),
            a("after", "stdout", matches="\nactive\nactive\n$"),
            a("sudoAfter", "stdout", equals="sudo: a password is required\nrc=1\n"),
            a("sudoersAfter", "stdout", equalsStep={"step": "sudoersBefore", "path": "stdout"}),
            a("status2", "json.mode", equals="service"), a("status2", "json.healthy", equals=True),
            ok("again"), a("again", "stdout", contains="restarted opute-host-agent.service"),
            scenario="The newcomer runs npx @opute/host-agent setup in a terminal and types the password once; "
                     "the agent's service restarts with no logout and no reboot (the same boot, the held login "
                     "still active); afterwards sudo -n is still refused and the sudoers files are unchanged; a "
                     "rerun succeeds"),
        req(SPEC, "The agent's setup command prepares the host as root",
            a("groups", "stdout", matches=r"^(\S+ )*incus-admin( |\n)"),
            a("acl", "stdout", equals=f"user:{UID}:rw\n"), a("aclAgain", "stdout", equals=f"user:{UID}:rw\n"),
            a("agentGroup", "stdout", equals="0\n"),
            a("podman", "stdout", equals="/usr/bin/podman\n"),
            res("builder", "isError", equals=False), res("builder", "structuredContent.path", equals="/usr/bin/podman"),
            a("podmanAgain", "stdout", equals="/usr/bin/podman\n"),
            res("sandbox", "isError", equals=False),
            res("sandbox", "structuredContent.uri", matches=":local:sandbox$"),
            direct("vms", "isError", **{"in": [False, "<absent>"]}),
            a("sandboxState", "stdout", equals="sandbox,RUNNING\n"),
            res("deleteSandbox", "isError", equals=False), a("sandboxGone", "stdout", equals="0\n"),
            direct("vmsAgain", "isError", **{"in": [False, "<absent>"]}),
            scenario="setup adds the newcomer to incus-admin, installs podman and gives the newcomer's uid read "
                     "and write on the live Incus socket; the restarted agent still lacks the group (its user "
                     "manager took its groups at boot) yet creates and deletes a VM, and finds the image builder; "
                     "a rerun leaves one entry"),
    ]
    cleanup = [{"id": "cleanSetup", "guest": (
        f"incus delete -f sandbox 2>/dev/null; "
        f"python3 -c 'import os; os.removexattr(\"{SOCKET}\", \"system.posix_acl_access\")' 2>/dev/null; "
        f"loginctl disable-linger {U} 2>/dev/null; systemctl stop e2e-setup-session.service 2>/dev/null; "
        f"loginctl terminate-user {U} 2>/dev/null; pkill -KILL -u {U} 2>/dev/null; "
        f"systemctl stop user@{UID}.service 2>/dev/null; for i in $(seq 80); do pgrep -u {U} >/dev/null || "
        f"break; sleep 0.25; done; userdel -r {U}; rm -rf {QS} {NODE} {KIT} /tmp/node-compile-cache "
        f"/var/tmp/sudo-lecture /var/lib/sudo/lectured/{U}; "
        # the snapshot's VM image, which create_vm unpacked into the default pool
        "incus storage volume list default -f csv | awk -F, '$1==\"image\"{print $2}' | "
        "xargs -r -I{} incus storage volume delete default image/{}; " + e4.PODMAN_CLEANUP + "true")}]
    dbus = f"processes//user.slice/user-{UID}.slice/user@{UID}.service/session.slice/dbus.service dbus-daemon"
    # the held login (its sshd and sleep) and the user manager it starts
    session = [*(f"processes//user.slice/user-{UID}.slice/{p}" for p in (
                   "session.scope sleep", "session.scope sshd",
                   f"user@{UID}.service/init.scope (sd-pam)", f"user@{UID}.service/init.scope systemd")), dbus,
               f"mounts//run/user/{UID} tmpfs",
               f"system/units/user@{UID}.service", f"system/units/user-runtime-dir@{UID}.service",
               f"system/units/user-{UID}.slice", f"system/units/run-user-{UID}.mount"]
    # what installing podman changes, without the agent user (opute, 1001) state of the OCI journeys
    podman = [e for e in e4.PODMAN_EFFECTS if "1001" not in e and "/home/opute/" not in e and not e.startswith("opute/")]
    allow = [f"files/{H}*", f"files/{NODE}*", f"files/{KIT}*", "files//tmp/node-compile-cache*",
             f"files//var/lib/systemd/linger/{U}",
             *(f"files//etc/{f}*" for f in ("passwd", "group", "shadow", "gshadow", "subuid", "subgid")),
             "linger", "system/units/e2e-setup-session*", "system/unitFiles/e2e-setup-session*",
             "processes//system.slice/e2e-setup-session* ssh",
             "incus/storage/default/used_by", "files//var/lib/incus/virtual-machines-bitmaps", e4.VM_IMAGE_VOLUME,
             *session, *podman, *e4.STACK_REINSTALL, *e4.APT_STATE, *e4.VM_KERNEL,
             # rootless podman, which ensure_oci_builder runs as the newcomer: its pause scope and overlayfs
             f"processes//user.slice/user-{UID}.slice/user@{UID}.service/user.slice/podman-pause-*", "modules/overlay"]
    persist = [*(f"files//etc/{f}-*" for f in ("passwd", "group", "shadow", "gshadow")),
               *(f"files//etc/{f}*" for f in ("subuid", "subgid")),
               f"system/units/user@{UID}.service", f"system/units/user-runtime-dir@{UID}.service",
               f"system/units/user-{UID}.slice", "files//var/lib/incus/virtual-machines-bitmaps",
               "modules/overlay",
               *e4.STACK_REINSTALL, *e4.APT_STATE, *e4.VM_KERNEL]
    files = {**base.TOOL_FILES, "node": inp("${PARITY}/setup/node-v22.14.0-linux-x64.tar.xz"),
             "binary": inp(BINARY), "launcher": inp(LAUNCHER)}
    return e4.journey(
        "m53.setup", "e2e-setup",
        "A newcomer without passwordless sudo prepares the host with one command (m53, D69): the agent's root "
        "steps are refused and name npx @opute/host-agent setup; setup, run once in a terminal with the password "
        "typed once, installs what is missing and lets the running service create a VM with no logout, reboot "
        "or sudoers change. Pass: every step holds with the launcher and agent under test.",
        reqs, steps, cleanup, allow=allow, persist=persist, minutes=28,
        optional={dbus: "the user's bus starts on demand from a login",
                  "system/units/packagekit.service": "PackageKit, which apt's hook starts, exits on its own idle timer",
                  **e4.APT_OPTIONAL, **e4.PODMAN_OPTIONAL},
        inputs={"agent": "the agent binary under test, run by the launcher under test as a lingering newcomer's "
                         "service on port 3214; the VM's own agent keeps 3014",
                "launcher": LAUNCHER, "binary": BINARY, "files": files})


JOURNEYS = [setup]


def render() -> dict[str, str]:
    import json
    return {f"{j['id']}.json": json.dumps(j, indent=1) + "\n" for j in (make() for make in JOURNEYS)}


if __name__ == "__main__":
    for name, text in render().items():
        (HERE / name).write_text(text)
        print(name)
