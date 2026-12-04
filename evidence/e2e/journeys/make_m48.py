#!/usr/bin/env python3
"""Write the late-provider journey (m48, D64) as JSON.

  python3 evidence/e2e/journeys/make_m48.py

The VM is built from the 0.7.1 candidate (`E2E_VERSION=0.7.1 devvm.py build
--rust-release <candidate>`). e2e-7's public site comes up at e2e-c11-<run>,
with the m46 site recipes on neutral tunneling names and the Cloudflare
provider's default 1.1.0 activation. Then the agent restarts while both
providers are stopped, as on a host whose units start in the other order:

- the agent comes up healthy, logs each active generation's restore as
  pending, and lists none of their tools;
- the providers start, and without another agent restart both generations
  are restored and their tools listed again (gate e2e-late-provider);
- the tunnel made before the restart still probes routed.

Then the rest of e2e-7 runs on the restored providers: the site recipe runs
again, a pod is deleted and comes back, the page serves, and the teardown
recipe removes the CNAME, the tunnel and the guest.
"""
from __future__ import annotations

import json
import os

import make_connectors as m38
import make_e2e1 as base
import make_e2e7 as e7
import make_provider_neutral as m46
from make_e2e1 import HERE, a, req
from make_e2e3a import call, direct

GATES = ["e2e-late-provider"]
VERSION = os.environ.get("E2E_LATE_PROVIDER_VERSION", "0.7.1")
REL = f"/opt/opute-e2e/releases/rust/v{VERSION}"
CANDIDATE = os.environ.get("E2E_LATE_PROVIDER_CANDIDATE", "${PARITY}/e2e/release/rust-0.7.1-rc1")
RESTORE_SPEC = "openspec/specs/provider-restore/spec.md"
N = 11
HOST = m38.host(N)
TUNNELING = m46.TUNNELING
PROBE = TUNNELING + "probe-host-tunnel"
PROVIDER_IDS = ["k3s", "cloudflare"]
UNIT = "opute-bootstrap-mcp.service"
PID = "/tmp/m48-agent-pid"


def user_units(action: str) -> str:
    units = " ".join(f"opute-provider-{p}.service" for p in PROVIDER_IDS)
    return f"runuser -u opute -- env XDG_RUNTIME_DIR=/run/user/$(id -u opute) systemctl --user {action} {units}"


def journal(since: str, message: str) -> str:
    return f"{{ journalctl -q -o cat -u {UNIT} --since \"@{since}\" | grep -c -F \"msg=\\\"{message}\" || true; }}"


def late_start() -> str:
    """Stop the providers, restart the agent, and count the restores it logs as pending."""
    return (f"{user_units('stop')} && date +%s > {PID}.since && sleep 1 && systemctl restart {UNIT} && "
            "for i in $(seq 120); do curl -fsS -o /dev/null http://127.0.0.1:3014/health && break; sleep 0.5; done && "
            f"systemctl show -p MainPID --value {UNIT} > {PID} && sleep 2 && "
            + journal(f"$(cat {PID}.since)", "provider generation restore pending"))


def unlisted(name: str) -> str:
    """One tools/list: whether `name` is listed."""
    return ("python3 -c 'import sys, json; sys.path.insert(0, \"/opt/opute-e2e/guest\"); import mcpwire\n"
            "r = mcpwire.mcp(3014, sys.argv[1], \"tools/list\")\n"
            "names = [t[\"name\"] for t in ((r.get(\"body\") or {}).get(\"result\") or {}).get(\"tools\") or []]\n"
            f"print(json.dumps({{\"listed\": \"{name}\" in names, \"tools\": len(names)}}))' '${{TOKEN}}'")


def late_restored() -> str:
    """The restores the agent logged since its restart, and whether it is still the same process."""
    return (journal(f"$(cat {PID}.since)", "provider generation restored") + " && "
            f"if [ \"$(systemctl show -p MainPID --value {UNIT})\" = \"$(cat {PID})\" ]; then echo same; "
            f"else echo restarted; fi && rm -f {PID} {PID}.since")


def late_steps(args: dict) -> list[dict]:
    return [
        call("before", PROBE, args),
        {"id": "lateStart", "guest": late_start(), "confirms": ["upStart"]},
        {"id": "lateHealth", "health": True},
        {"id": "lateAbsent", "guest": unlisted(PROBE), "confirms": ["lateStart"]},
        {"id": "lateProviders", "guest": user_units("start"), "confirms": ["lateStart"]},
        {"id": "lateBack", "guest": e7.listed(PROBE), "confirms": ["lateProviders"]},
        {"id": "lateRestored", "guest": late_restored(), "confirms": ["lateBack"]},
        call("after", PROBE, args),
    ]


def requirements() -> list[dict]:
    return [
        req(RESTORE_SPEC, "Active provider generations are restored when their provider answers",
            direct("before", "structuredContent.routed", equals=True),
            a("lateStart", "stdout", equals=f"{len(PROVIDER_IDS)}\n"),
            a("lateAbsent", "json.listed", equals=False),
            scenario="The agent starts before its providers: it serves, logs each active generation's restore as "
                     "pending, and lists none of their tools"),
        req(RESTORE_SPEC, "Active provider generations are restored when their provider answers",
            a("lateBack", "json.listed", equals=True),
            a("lateRestored", "stdout", equals=f"{len(PROVIDER_IDS)}\nsame\n"),
            direct("after", "isError", **{"in": [False, "<absent>"]}),
            direct("after", "structuredContent.routed", equals=True),
            scenario="The providers start later: without another agent restart both generations are restored, "
                     "their tools are listed, and the tunnel made before the restart still probes routed"),
    ]


def journey() -> dict:
    patched = {"REL": REL, "HOST": HOST, "TUNNEL": m38.tunnel_name(N),
               "DOH": e7.DOH.replace(e7.HOST, HOST),
               "TUNNEL_ARGS": {**e7.TUNNEL_ARGS, "hostname": HOST, "tunnelName": m38.tunnel_name(N)},
               "PROVIDERS": [p if p["id"] != "cloudflare" else
                             {**p, "activate": "cloudflare-activate-tunneling-1.1.0.yaml",
                              "probe": PROBE,
                              "descriptor": {**p["descriptor"], "capabilities": [
                                  *p["descriptor"]["capabilities"],
                                  {"id": "opute.capability.dns-security.v1", "version": 1}]}}
                             for p in e7.PROVIDERS],
               "recipe_files": m46.recipe_files, "teardown_recipe": m46.teardown_recipe}
    saved = {k: getattr(e7, k) for k in patched}
    for k, v in patched.items():
        setattr(e7, k, v)
    try:
        steps, reqs, cleanup = e7.steps(), e7.requirements(), e7.cleanup()
        tunnel_args = e7.TUNNEL_ARGS
    finally:
        for k, v in saved.items():
            setattr(e7, k, v)
    next(s for s in steps if s["id"] == "tunnelGone")["tool"] = PROBE
    next(s for s in steps if s["id"] == "siteRecipe")["arguments"]["content"] = e7.literal(m46.site_recipe())
    next(s for s in steps if s["id"] == "downRecipe")["arguments"]["content"] = e7.literal(m46.teardown_recipe())
    # the site is up: restart the agent ahead of its providers before the recipe runs again
    at = next(i for i, s in enumerate(steps) if s["id"] == "againStart")
    steps[at:at] = late_steps(tunnel_args)
    for r in reqs:
        r["spec"] = m38.archived(r["spec"])
    reqs += requirements()
    inputs = {**e7.INPUTS, "agent": base.AGENT.replace(base.RUST_VERSION, VERSION),
              "hostname": f"{HOST} and a CNAME the Cloudflare provider creates in the owner's opute.io zone and "
                          "removes",
              "activation": "evidence/e2e/journeys/inputs/cloudflare-activate-tunneling-1.1.0.yaml",
              "candidate": CANDIDATE}
    return base.journey(
        "m48.late-provider",
        "Providers that start after the agent (D64): e2e-7's public site at e2e-c11-<run> comes up on the 0.7.1 "
        "candidate; the agent restarts while both providers are stopped, serves without their tools, and restores "
        "both once they start, without another restart; the tunnel still probes routed, and the rest of e2e-7 runs "
        "through the teardown recipe.",
        inputs, reqs, steps, cleanup, allow=e7.EFFECTS + e7.PERSIST, persist=e7.PERSIST, minutes=30,
        gate=GATES[0], optional={**e7.OPTIONAL,
                                 "system/units/packagekit.service": "PackageKit's unit appears only when apt's hook "
                                                                    "starts it"})


def main() -> None:
    j = journey()
    (HERE / f"{j['id']}.json").write_text(json.dumps(j, indent=1, sort_keys=True) + "\n")
    print(j["id"], len(j["steps"]), "steps")


if __name__ == "__main__":
    os.chdir(e7.REPO)
    main()
