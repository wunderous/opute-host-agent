#!/usr/bin/env python3
"""Write the one-name-per-effect journey (m47, D63) as JSON.

  python3 evidence/e2e/journeys/make_m47.py

The VM is built from the published 0.6.0 release set (rust-0.6.0-rc2,
byte-identical: `E2E_VERSION=0.6.0 devvm.py build`). e2e-7's public site comes
up at e2e-c10-<run> on 0.6.0, with the m46 site recipes on neutral tunneling
names and the Cloudflare provider's default 1.1.0 activation. Then the host is
upgraded in place, as a host upgrades: the agent and both providers stop, the
0.7.0 candidate's binaries replace theirs, and they start on the same state.
On the candidate (gate e2e-one-name):

- the 0.6.0 tunnel still probes routed, and the site recipe runs again and
  serves (D63: no stored state is rewritten);
- tools/list holds none of the 20 former D19/D21/D22 tool names and no former
  D23 value, and the serving runtime publishes container-engine;
- each former tool name is an unknown tool, and each former field and value
  is refused before anything runs.

Then the rest of e2e-7 runs on the candidate: a pod is deleted and comes back,
the page serves again, and the teardown recipe removes the CNAME, the tunnel
and the guest.
"""
from __future__ import annotations

import json
import os

import make_connectors as m38
import make_e2e1 as base
import make_e2e7 as e7
import make_provider_neutral as m46
from make_e2e1 import HERE, a, inp, req
from make_e2e3a import call, direct, res, task

GATES = ["e2e-one-name"]
VERSION = "0.6.0"
REL = f"/opt/opute-e2e/releases/rust/v{VERSION}"
TARGET = os.environ.get("E2E_ONE_NAME_TARGET", "0.7.0")
CANDIDATE = os.environ.get("E2E_ONE_NAME_CANDIDATE", "${PARITY}/e2e/release/rust-0.7.0-rc2")
CH = "openspec/specs/"
HOST_SPEC = CH + "neutral-host-tool-names/spec.md"
INSTANCE_SPEC = CH + "neutral-instance-tool-names/spec.md"
CLUSTER_SPEC = CH + "neutral-cluster-tool-names/spec.md"
OCI_SPEC = CH + "neutral-oci-selector-values/spec.md"
TYPES_SPEC = CH + "neutral-resource-types/spec.md"
N = 10
HOST = m38.host(N)
TUNNELING = m46.TUNNELING
NAMES = json.loads((e7.REPO / "crates/host-agent/catalog/neutral-names.json").read_text())
FORMER = sorted(NAMES["tools"])
FORMER_VALUES = sorted(NAMES["values"]["map"])
VALUE_FIELDS = {tool: fields for tool, fields in NAMES["values"]["tools"].items()}
STAGE = "/opt/opute-e2e/m47"
AGENT_BIN = "/home/opute/.local/share/opute/opute-host-agent"
PROVIDER_IDS = ["k3s", "cloudflare"]
CANDIDATE_FILES = {"candidate": inp(CANDIDATE + "/host-agent-linux-x64.gz"),
                   "providerK3s": inp(CANDIDATE + "/opute-provider-k3s-linux-x64"),
                   "providerCloudflare": inp(CANDIDATE + "/opute-provider-cloudflare-linux-x64")}
# the upgrade's own effects: the staged candidate files and the binaries it replaced stay, as on an upgraded host
UPGRADED = [f"files/{STAGE}", *[f"files/{STAGE}/{name}" for name in ("host-agent-linux-x64.gz",
            "opute-provider-k3s-linux-x64", "opute-provider-cloudflare-linux-x64")], f"files/{AGENT_BIN}/sha256",
            *[f"files/{REL}/opute-provider-{p}-linux-x64/sha256" for p in PROVIDER_IDS]]
COPIES = {"candidate": "host-agent-linux-x64.gz", "providerK3s": "opute-provider-k3s-linux-x64",
          "providerCloudflare": "opute-provider-cloudflare-linux-x64"}


def listing() -> str:
    """The former names and values tools/list shows, and the serving runtime's enum."""
    return ("python3 -c 'import sys, json; sys.path.insert(0, \"/opt/opute-e2e/guest\"); import mcpwire\n"
            "r = mcpwire.mcp(3014, sys.argv[1], \"tools/list\")\n"
            "tools = {t[\"name\"]: t for t in ((r.get(\"body\") or {}).get(\"result\") or {}).get(\"tools\") or []}\n"
            f"former, values, fields = {json.dumps(FORMER)}, {json.dumps(FORMER_VALUES)}, "
            f"{json.dumps(VALUE_FIELDS)}\n"
            "seen = sorted(f\"{t}.{f}={v}\" for t, fs in fields.items() if t in tools for f in fs\n"
            "              for v in tools[t][\"inputSchema\"][\"properties\"][f].get(\"enum\", []) if v in values)\n"
            "serving = tools[\"reconcile_serving_assignment\"][\"inputSchema\"][\"properties\"][\"runtime\"][\"enum\"]\n"
            "print(json.dumps({\"former\": sorted(n for n in former if n in tools), \"formerValues\": seen,\n"
            "                  \"servingRuntime\": serving, \"tools\": len(tools)}, sort_keys=True))' '${TOKEN}'")


def user_units(action: str) -> str:
    units = " ".join(f"opute-provider-{p}.service" for p in PROVIDER_IDS)
    return (f"runuser -u opute -- env XDG_RUNTIME_DIR=/run/user/$(id -u opute) systemctl --user {action} {units}")


def upgrade() -> str:
    """The in-place upgrade: stop, replace the agent's and the providers' binaries, start on the same state.

    m47-r2 started the agent before the providers: it skipped their restore ("provider generation restore
    skipped", connection refused) and published none of their tools, as any release does."""
    providers = " && ".join(f"install -m 0755 {STAGE}/opute-provider-{p}-linux-x64 "
                            f"{REL}/opute-provider-{p}-linux-x64" for p in PROVIDER_IDS)
    return (f"{user_units('stop')} && systemctl stop opute-bootstrap-mcp.service && "
            f"gzip -dc {STAGE}/host-agent-linux-x64.gz > /tmp/oha && "
            f"install -o opute -g opute -m 0755 /tmp/oha {AGENT_BIN} && rm /tmp/oha && {providers} && "
            # the agent reconnects its active providers only as it starts, so they start first
            f"{user_units('start')} && "
            "for p in 4320 4330; do for i in $(seq 60); do ss -ltnH \"sport = :$p\" | grep -q . && break; "
            "sleep 0.5; done; done && "
            "systemctl start opute-bootstrap-mcp.service && "
            "for i in $(seq 120); do curl -fsS -o /dev/null http://127.0.0.1:3014/health && break; sleep 0.5; done && "
            f"{AGENT_BIN} --version")


def upgrade_steps(args: dict) -> list[dict]:
    return [
        call("before", TUNNELING + "probe-host-tunnel", args),
        {"id": "upgrade", "guest": upgrade(), "confirms": ["upStart"]},
        {"id": "upgradedHealth", "health": True},
        {"id": "providersBack", "guest": e7.listed(TUNNELING + "probe-host-tunnel"), "confirms": ["upgrade"]},
        call("after", TUNNELING + "probe-host-tunnel", args),
    ]


def roots_task(id_: str, tool: str, args: dict) -> list[dict]:
    """A task-aware call that also needs the roots capability, and its poll."""
    return [{**step, "meta": e7.ROOTS_META} for step in task(id_, tool, args)]


def refusal_steps() -> list[dict]:
    return [
        {"id": "listing", "guest": listing(), "confirms": ["upgrade"]},
        *[call(f"gone{i}", name, {}) for i, name in enumerate(FORMER)],
        # a former field and value: refused before any Consumer runs
        *roots_task("fieldGpu", "provision_container", {"containerName": "e2e-m47-never", "wslGpuLibs": True}),
        *roots_task("fieldPackage", "install_virtualization_stack", {"incusPackage": "incus"}),
        *roots_task("valueBuilder", "ensure_oci_builder", {"builder": "podman"}),
        call("valueRuntime", "inspect_container_storage", {"runtime": "podman"}),
        call("typeGone", "list_pods", {"uri": "cloudflared:e2e:m47"}),
        {"id": "neverProvisioned", "guest": "incus list -f csv -c n | grep -c -x e2e-m47-never; true",
         "confirms": ["fieldGpu"]},
    ]


def requirements() -> list[dict]:
    refused_field = lambda step, field, tool: [  # noqa: E731
        res(step, "isError", equals=True),
        res(step, "content[0].text", contains=f"\"{field}\" is not an argument of \"{tool}\"")]
    return [
        req(TYPES_SPEC, "No resource type names a vendor's tool",
            direct("before", "structuredContent.routed", equals=True),
            a("upgrade", "stdout", matches="^" + TARGET.replace(".", "\\.") + "\n$"),
            a("providersBack", "json.listed", equals=True),
            direct("after", "isError", **{"in": [False, "<absent>"]}),
            direct("after", "structuredContent.routed", equals=True),
            scenario="State from 0.6.0 starts: the tunnel 0.6.0 made probes routed, the host is upgraded in place to "
                     "the candidate, and on the same state the tunnel still probes routed"),
        req(TYPES_SPEC, "No resource type names a vendor's tool",
            direct("typeGone", "isError", equals=True),
            direct("typeGone", "structuredContent.code", equals="resource_binding"),
            direct("typeGone", "content[0].text", contains="unknown resource type: \"cloudflared\""),
            scenario="A URI naming the former type is refused as an unknown resource type"),
        req(HOST_SPEC, "Former host tool names are unknown tools",
            a("listing", "json.former", equals=[]),
            *[c for i, name in enumerate(FORMER) for c in (
                a(f"gone{i}", "response.body.error.code", equals=-32602),
                a(f"gone{i}", "response.body.error.message", contains=f"unknown tool \"{name}\""))],
            scenario="A call by the former name: none of the 20 former names is listed, and each is answered with "
                     "-32602 unknown tool"),
        req(HOST_SPEC, "Former host tool names are unknown tools",
            *refused_field("fieldPackage", "incusPackage", "install_virtualization_stack"),
            scenario="The former field incusPackage is refused"),
        req(INSTANCE_SPEC, "The former instance name and field are refused",
            *refused_field("fieldGpu", "wslGpuLibs", "provision_container"),
            a("neverProvisioned", "stdout", equals="0\n"),
            scenario="A call with the former field: refused, and no container is provisioned"),
        req(CLUSTER_SPEC, "Former cluster tool names are unknown tools",
            *[a(f"gone{FORMER.index(n)}", "response.body.error.code", equals=-32602)
              for n in FORMER if "k8s" in n or "kubernetes" in n or "helm" in n],
            scenario="A call with a former cluster name is an unknown tool"),
        req(OCI_SPEC, "OCI selector values follow the neutral value map",
            a("listing", "json.formerValues", equals=[]),
            a("listing", "json.servingRuntime", equals=["process", "container-engine", "kubernetes"]),
            scenario="The catalog lists the neutral values, including the serving runtime's container-engine"),
        req(OCI_SPEC, "Former OCI selector values are refused",
            res("valueBuilder", "isError", equals=True),
            res("valueBuilder", "content[0].text", contains="property \"builder\": value podman is not in enum"),
            direct("valueRuntime", "isError", equals=True),
            direct("valueRuntime", "content[0].text", contains="property \"runtime\": value podman is not in enum"),
            scenario="A call with a former value is refused by input validation"),
    ]


def journey() -> dict:
    patched = {"REL": REL, "HOST": HOST, "TUNNEL": m38.tunnel_name(N),
               "DOH": e7.DOH.replace(e7.HOST, HOST),
               "TUNNEL_ARGS": {**e7.TUNNEL_ARGS, "hostname": HOST, "tunnelName": m38.tunnel_name(N)},
               "PROVIDERS": [p if p["id"] != "cloudflare" else
                             {**p, "activate": "cloudflare-activate-tunneling-1.1.0.yaml",
                              "probe": TUNNELING + "probe-host-tunnel",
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
    next(s for s in steps if s["id"] == "tunnelGone")["tool"] = TUNNELING + "probe-host-tunnel"
    next(s for s in steps if s["id"] == "siteRecipe")["arguments"]["content"] = e7.literal(m46.site_recipe())
    next(s for s in steps if s["id"] == "downRecipe")["arguments"]["content"] = e7.literal(m46.teardown_recipe())
    copies = [{"id": f"{key}Copy", "copy": key, "to": f"{STAGE}/{name}"} for key, name in COPIES.items()]
    at = next(i for i, s in enumerate(steps) if s["id"] == "wire") + 1
    steps[at:at] = copies
    # the site is up on 0.6.0: upgrade before the recipe runs again, so the rest of e2e-7 runs on the candidate
    at = next(i for i, s in enumerate(steps) if s["id"] == "againStart")
    steps[at:at] = upgrade_steps(tunnel_args) + refusal_steps()
    for r in reqs:
        r["spec"] = m38.archived(r["spec"])
    reqs += requirements()
    inputs = {**e7.INPUTS, "agent": base.AGENT.replace(base.RUST_VERSION, VERSION).replace(
                  "release candidate", "published release, upgraded in place to the candidate"),
              "hostname": f"{HOST} and a CNAME the Cloudflare provider creates in the owner's opute.io zone and "
                          "removes",
              "activation": "evidence/e2e/journeys/inputs/cloudflare-activate-tunneling-1.1.0.yaml",
              "files": {**e7.FILES, **CANDIDATE_FILES}}
    return base.journey(
        "m47.one-name",
        "One name per effect (D63): e2e-7's public site at e2e-c10-<run> comes up on the published 0.6.0, the host "
        "is upgraded in place to the 0.7.0 candidate and the tunnel still probes routed; the catalog lists no former "
        "name or value, each former name is an unknown tool, each former field and value is refused, and the rest of "
        "e2e-7 runs on the candidate through the teardown recipe.",
        inputs, reqs, steps, cleanup, allow=e7.EFFECTS + e7.PERSIST + UPGRADED,
        persist=e7.PERSIST + UPGRADED, minutes=30, gate=GATES[0],
        optional={**e7.OPTIONAL,
                  "system/units/packagekit.service": "PackageKit's unit appears only when apt's hook starts it"})


def main() -> None:
    j = journey()
    (HERE / f"{j['id']}.json").write_text(json.dumps(j, indent=1, sort_keys=True) + "\n")
    print(j["id"], len(j["steps"]), "steps")


if __name__ == "__main__":
    os.chdir(e7.REPO)
    main()
