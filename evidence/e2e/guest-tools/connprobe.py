#!/usr/bin/env python3
"""Where a cloudflared connector keeps its run token (m38), run as root inside the dev VM.

  connprobe.py host --unit U --scope user|system [--state DIR]...
      a connector unit on the dev VM itself
  connprobe.py guest --instance I --unit U
      a connector unit inside an Incus guest
  connprobe.py pod --instance I --namespace NS --deployment D
      a connector Deployment in the K3s cluster that runs in guest I

Each reads the unit (or the Deployment) and the token file it names, then
looks for that token in: the unit or pod spec, every process's arguments and
environment (on the host, in the guest, or in the guest that runs the pod),
the journal of that system, and every file under each --state directory.
The token is never printed: only paths, modes, owners, counts and whether
each place holds it.
"""
import argparse
import base64
import json
import os
import pwd
import re
import stat
import subprocess
import sys

OPUTE_HOME = "/home/opute"


def sh(argv, stdin=None):
    p = subprocess.run(argv, capture_output=True, text=True, input=stdin)
    return p.returncode, p.stdout, p.stderr


def forms(token):
    """The token raw and base64-encoded at each alignment."""
    out = [token]
    for i in range(3):
        encoded = base64.b64encode(token.encode()[i:]).decode()
        out.append(encoded[2:-2])
    return [f for f in out if len(f) >= 16]


def found(text, token):
    return any(f in text for f in forms(token))


def processes(prefix):
    """(argv, environ) of every process, through `prefix` (a guest exec) when given."""
    script = ("for p in /proc/[0-9]*; do a=$(tr '\\0' ' ' < $p/cmdline 2>/dev/null); "
              "e=$(tr '\\0' ' ' < $p/environ 2>/dev/null); [ -n \"$a\" ] && printf '%s\\t%s\\n' \"$a\" \"$e\"; done")
    _, out, _ = sh(prefix + ["sh", "-c", script])
    return [tuple((line.split("\t", 1) + [""])[:2]) for line in out.splitlines()]


def process_facts(prefix, token, token_file):
    procs = processes(prefix)
    connectors = [argv for argv, _ in procs if "cloudflared" in argv and "tunnel" in argv]
    return {"connectorProcesses": len(connectors),
            "readsTokenFile": any(f"--token-file {token_file}" in argv for argv in connectors),
            "argvHolds": sum(1 for argv, _ in procs if found(argv, token)),
            "environHolds": sum(1 for _, env in procs if found(env, token))}


def journal_holds(prefix, token):
    _, out, _ = sh(prefix + ["journalctl", "--no-pager", "-o", "cat"])
    return found(out, token)


def scan(dirs, token, skip):
    hits = []
    for root in dirs:
        for base, _, names in os.walk(root):
            for name in names:
                path = os.path.join(base, name)
                if path in skip:
                    continue
                try:
                    data = open(path, "rb").read(64 * 1024 * 1024).decode(errors="replace")
                except OSError:
                    continue
                if found(data, token):
                    hits.append(path)
    return sorted(hits)


def unit_facts(text):
    exec_start = next((line for line in text.splitlines() if line.startswith("ExecStart=")), "")
    m = re.search(r"--token-file (\S+)", exec_start)
    return {"tokenFileFlag": bool(m), "environmentFile": "EnvironmentFile=" in text,
            "execStart": re.sub(r"--token-file \S+", "--token-file FILE", exec_start)}, (m.group(1) if m else None)


def host(a):
    unit = (f"/etc/systemd/system/{a.unit}" if a.scope == "system"
            else f"{OPUTE_HOME}/.config/systemd/user/{a.unit}")
    if not os.path.exists(unit):
        return {"unitPresent": False, "unit": unit}
    text = open(unit).read()
    out, path = unit_facts(text)
    out.update({"unitPresent": True, "unit": unit})
    env_file = re.search(r"^EnvironmentFile=-?(\S+)", text, re.M)
    if path is None and env_file is None:
        return out
    if path is None:
        # the public-MCP connector: the token is the file's one KEY=value line
        path = env_file.group(1).replace("%h", OPUTE_HOME)
        lines = [line for line in open(path).read().splitlines() if line and not line.startswith("#")]
        token = lines[0].split("=", 1)[1].strip() if lines else ""
        out["envFileKeys"] = [line.split("=", 1)[0] for line in lines]
    else:
        path = path.replace("%h", OPUTE_HOME)
        token = open(path).read().strip()
    st = os.stat(path)
    out.update({"tokenFile": path, "mode": oct(stat.S_IMODE(st.st_mode)), "owner": pwd.getpwuid(st.st_uid).pw_name,
                "dirMode": oct(stat.S_IMODE(os.stat(os.path.dirname(path)).st_mode)),
                "tokenLength": len(token), "unitHolds": found(text, token),
                **process_facts([], token, path), "journalHolds": journal_holds([], token),
                "stateHits": scan(a.state, token, {path})})
    if a.scope == "system":
        _, active, _ = sh(["systemctl", "is-active", a.unit])
    else:
        uid = pwd.getpwnam("opute").pw_uid
        _, active, _ = sh(["runuser", "-u", "opute", "--", "env", f"XDG_RUNTIME_DIR=/run/user/{uid}",
                           "systemctl", "--user", "is-active", a.unit])
    out["active"] = active.strip()
    return out


def guest(a):
    run = ["incus", "exec", a.instance, "--"]
    code, text, err = sh(run + ["cat", f"/etc/systemd/system/{a.unit}"])
    if code != 0:
        return {"unitPresent": False, "error": err.strip()[-200:]}
    out, path = unit_facts(text)
    out["unitPresent"] = True
    if path is None:
        return out
    _, st, _ = sh(run + ["stat", "-c", "%a %U", path, os.path.dirname(path)])
    _, token, _ = sh(run + ["cat", path])
    token = token.strip()
    _, active, _ = sh(run + ["systemctl", "is-active", a.unit])
    lines = st.split("\n")
    out.update({"tokenFile": path, "mode": "0o" + lines[0].split()[0], "owner": lines[0].split()[1],
                "dirMode": "0o" + lines[1].split()[0], "tokenLength": len(token), "unitHolds": found(text, token),
                **process_facts(run, token, path), "journalHolds": journal_holds(run, token),
                "hostJournalHolds": journal_holds([], token), "active": active.strip()})
    return out


def pod(a):
    kubectl = ["incus", "exec", a.instance, "--", "k3s", "kubectl", "-n", a.namespace]
    code, raw, err = sh(kubectl + ["get", "deployment", a.deployment, "-o", "json"])
    if code != 0:
        return {"deploymentPresent": False, "error": err.strip()[-200:]}
    deployment = json.loads(raw)
    spec = deployment["spec"]["template"]["spec"]
    container = spec["containers"][0]
    args = container.get("args") or []
    path = args[args.index("--token-file") + 1] if "--token-file" in args else None
    volumes = {v["name"]: v for v in spec.get("volumes") or []}
    mounts = [m for m in container.get("volumeMounts") or [] if path and m["mountPath"] == path]
    secret = volumes.get(mounts[0]["name"], {}).get("secret", {}) if mounts else {}
    token = ""
    if secret.get("secretName"):
        _, sraw, _ = sh(kubectl + ["get", "secret", secret["secretName"], "-o", "json"])
        data = json.loads(sraw).get("data") or {}
        key = (secret.get("items") or [{}])[0].get("key", "token")
        token = base64.b64decode(data.get(key, "")).decode(errors="replace").strip()
    _, ready, _ = sh(kubectl + ["get", "deployment", a.deployment, "-o", "jsonpath={.status.readyReplicas}"])
    _, pods, _ = sh(kubectl + ["get", "pods", "-o", "json"])
    run = ["incus", "exec", a.instance, "--"]
    return {"deploymentPresent": True, "tokenFileFlag": path is not None, "tokenFile": path,
            "secretName": secret.get("secretName"), "defaultMode": oct(secret["defaultMode"]) if "defaultMode" in secret
            else None, "readOnlyMount": bool(mounts and mounts[0].get("readOnly")),
            "envFromSecret": any("valueFrom" in e for e in container.get("env") or []),
            "tokenLength": len(token), "specHolds": found(json.dumps(deployment), token),
            "podsHold": found(pods, token), "readyReplicas": ready.strip(),
            **process_facts(run, token, path or "-"), "journalHolds": journal_holds(run, token),
            "hostJournalHolds": journal_holds([], token)}


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    h = sub.add_parser("host")
    h.add_argument("--unit", required=True)
    h.add_argument("--scope", choices=["user", "system"], required=True)
    h.add_argument("--state", action="append", default=[])
    g = sub.add_parser("guest")
    g.add_argument("--instance", required=True)
    g.add_argument("--unit", required=True)
    k = sub.add_parser("pod")
    k.add_argument("--instance", required=True)
    k.add_argument("--namespace", required=True)
    k.add_argument("--deployment", required=True)
    a = p.parse_args()
    json.dump({"host": host, "guest": guest, "pod": pod}[a.command](a), sys.stdout)


if __name__ == "__main__":
    main()
