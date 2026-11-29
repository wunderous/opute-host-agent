#!/usr/bin/env python3
"""Where a cloudflared connector keeps its run token (m39; m38 used connprobe.py), run as root inside the dev VM.

  connprobe2.py host --unit U --scope user|system [--state DIR]...
      a connector unit on the dev VM itself
  connprobe2.py guest --instance I --unit U
      a connector unit inside an Incus guest
  connprobe2.py pod --instance I --namespace NS --deployment D
      a connector Deployment in the K3s cluster that runs in guest I
  connprobe2.py records --dir DIR [--tunnel NAME]
      the Cloudflare provider's connector records (m39, D57), or only those of
      one tunnel: their modes, references, tunnels and connector kinds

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
    """(uid, argv, environ) of every process, through `prefix` (a guest exec) when given."""
    script = ("for p in /proc/[0-9]*; do a=$(tr '\\0' ' ' < $p/cmdline 2>/dev/null); "
              "e=$(tr '\\0' ' ' < $p/environ 2>/dev/null); u=$(awk '/^Uid:/{print $2}' $p/status 2>/dev/null); "
              "[ -n \"$a\" ] && printf '%s\\t%s\\t%s\\n' \"$u\" \"$a\" \"$e\"; done")
    _, out, _ = sh(prefix + ["sh", "-c", script])
    return [tuple((line.split("\t", 2) + ["", ""])[:3]) for line in out.splitlines()]


def process_facts(prefix, token, token_file):
    procs = processes(prefix)
    connectors = [(uid, argv) for uid, argv, _ in procs if "cloudflared" in argv and "tunnel" in argv]
    return {"connectorProcesses": len(connectors),
            "connectorUids": sorted({int(uid) for uid, _ in connectors if uid.isdigit()}),
            "readsTokenFile": any(f"--token-file {token_file}" in argv for _, argv in connectors),
            "argvHolds": sum(1 for _, argv, _ in procs if found(argv, token)),
            "environHolds": sum(1 for _, _, env in procs if found(env, token))}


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
    # the public-MCP unit runs `/bin/sh -c '...'`, so its path is shell-quoted
    path = m.group(1).strip("'\\") if m else None
    return {"tokenFileFlag": bool(m), "environmentFile": "EnvironmentFile=" in text,
            "execStart": re.sub(r"--token-file \S+", "--token-file FILE", exec_start)}, path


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
    # the token file as the kubelet projected it on the node, for each running pod
    files = []
    for item in json.loads(pods or "{}").get("items") or []:
        if item.get("metadata", {}).get("labels", {}).get("app") != a.deployment or not mounts:
            continue
        volume = (f"/var/lib/kubelet/pods/{item['metadata']['uid']}/volumes/kubernetes.io~secret/"
                  f"{mounts[0]['name']}/{mounts[0].get('subPath') or os.path.basename(path)}")
        _, st, _ = sh(run + ["stat", "-L", "-c", "%a %u %g", volume])
        files.append(st.strip())
    return {"deploymentPresent": True, "tokenFileFlag": path is not None, "tokenFile": path,
            "podSecurity": spec.get("securityContext") or {}, "containerSecurity": container.get("securityContext") or {},
            "projectedFiles": files,
            "secretName": secret.get("secretName"), "defaultMode": oct(secret["defaultMode"]) if "defaultMode" in secret
            else None, "readOnlyMount": bool(mounts and mounts[0].get("readOnly")),
            "envFromSecret": any("valueFrom" in e for e in container.get("env") or []),
            "tokenLength": len(token), "specHolds": found(json.dumps(deployment), token),
            "podsHold": found(pods, token), "readyReplicas": ready.strip(),
            **process_facts(run, token, path or "-"), "journalHolds": journal_holds(run, token),
            "hostJournalHolds": journal_holds([], token)}


def records(a):
    """The provider's connector records: their directory's mode and each record's mode and contents' shape."""
    if not os.path.isdir(a.dir):
        return {"dirPresent": False, "count": 0, "records": []}
    out = []
    for name in sorted(os.listdir(a.dir)):
        path = os.path.join(a.dir, name)
        entry = {"file": name, "mode": oct(stat.S_IMODE(os.stat(path).st_mode))}
        try:
            record = json.load(open(path))
            entry.update({"reference": record.get("reference"), "tunnelName": record.get("tunnelName"),
                          "kind": (record.get("connector") or {}).get("kind"), "keys": sorted(record)})
        except (OSError, ValueError):
            entry["unreadable"] = True
        if not a.tunnel or entry.get("tunnelName") == a.tunnel:
            out.append(entry)
    return {"dirPresent": True, "dirMode": oct(stat.S_IMODE(os.stat(a.dir).st_mode)), "count": len(out),
            "records": out}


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
    r = sub.add_parser("records")
    r.add_argument("--dir", required=True)
    r.add_argument("--tunnel", default="")
    a = p.parse_args()
    json.dump({"host": host, "guest": guest, "pod": pod, "records": records}[a.command](a), sys.stdout)


if __name__ == "__main__":
    main()
