#!/usr/bin/env python3
"""Write the tunnel-move journey (m51, D67) as JSON.

  python3 evidence/e2e/journeys/make_m51.py

The VM is built from the 0.7.4 candidate (`E2E_VERSION=0.7.4 devvm.py build
--rust-release <candidate>`). e2e-7's public site comes up at e2e-c13-<run>
behind tunnel A. Then the hostname moves to a second tunnel, B, with its own
connector in the same cluster, and tunnel A is removed:

- B's ensure points the hostname's CNAME at B;
- A's removal deletes A's connector and tunnel, and keeps the CNAME, which is
  B's now (gate e2e-tunnel-move);
- the site still answers, through B.

Then B is removed (its CNAME goes with it) and the rest of e2e-7 runs through
the teardown recipe.

Run against 0.7.3 (`E2E_MOVE_VERSION=0.7.3 E2E_MOVE_CANDIDATE=...`), A's
removal deletes B's CNAME and the site stops answering: the failing-first run.
"""
from __future__ import annotations

import json
import os

import make_connectors as m38
import make_connectors2 as m39
import make_e2e1 as base
import make_e2e7 as e7
import make_provider_neutral as m46
from make_e2e1 import HERE, a, req
from make_e2e3a import direct, res, task

GATES = ["e2e-tunnel-move"]
VERSION = os.environ.get("E2E_MOVE_VERSION", "0.7.4")
REL = f"/opt/opute-e2e/releases/rust/v{VERSION}"
CANDIDATE = os.environ.get("E2E_MOVE_CANDIDATE", "${PARITY}/e2e/release/rust-0.7.4-rc1")
SPEC = "openspec/specs/cloudflare-tunneling/spec.md"
N = 13
HOST = m38.host(N)
TUNNEL_A = m38.tunnel_name(N)
TUNNEL_B = TUNNEL_A + "-b"
# The tunnel's CNAME is proxied, so a resolver answers the name with Cloudflare's addresses, never the CNAME: an A
# answer means the record is there, none means it is gone.
DOH = "https://cloudflare-dns.com/dns-query?name=" + HOST + "&type=A"
RESOLVES = "\"Answer\""


def tunnel_a() -> dict:
    return {**e7.TUNNEL_ARGS, "hostname": HOST, "tunnelName": TUNNEL_A}


def tunnel_b() -> dict:
    return {**tunnel_a(), "bindingId": "site-b", "tunnelName": TUNNEL_B, "namespace": "connector-b",
            "name": "cloudflared-b", "manageHostConnector": True}


def move_steps() -> list[dict]:
    tunneling = m46.TUNNELING
    return [
        *task("moveB", tunneling + "ensure-host-tunnel", tunnel_b(), timeout=900,
              capture={"REFB": m39.CONNECTOR_REF}),
        {"id": "dnsB", "fetch": DOH, "headers": {"Accept": "application/dns-json"},
         "until": {"path": "response.body", "matches": RESOLVES}, "retryTimeout": 300, "interval": 10,
         "confirms": ["moveB"]},
        *task("removeA", tunneling + "remove-host-tunnel", tunnel_a()),
        {"id": "aGone", "guest": (f"incus exec {e7.NAME} -- k3s kubectl -n cloudflare-connector get deploy "
                                  "--no-headers 2>/dev/null | wc -l"), "confirms": ["removeA"]},
        call_probe("probeA", tunnel_a()),
        # A's tunnel is gone and B's probe finds the hostname routed, so the record that still resolves is B's
        {"id": "dnsAfter", "fetch": DOH, "headers": {"Accept": "application/dns-json"}, "retryTimeout": 120,
         "until": {"path": "response.body", "matches": RESOLVES}, "interval": 10},
        {"id": "pageAfter", "fetch": f"https://{HOST}/", "until": {"path": "response.status", "in": [200]},
         "retryTimeout": 180, "interval": 10, "confirms": ["removeA"]},
        call_probe("probeB", tunnel_b()),
        *task("removeB", tunneling + "remove-host-tunnel", m39.by_reference("site-b", tunnel_b()["localTarget"], "REFB")),
        {"id": "dnsGone", "fetch": DOH, "headers": {"Accept": "application/dns-json"},
         "until": {"path": "response.body", "matches": "^(?![\\s\\S]*\"Answer\")"}, "retryTimeout": 360,
         "interval": 10, "confirms": ["removeB"]},
    ]


def call_probe(id_: str, args: dict) -> dict:
    return {"id": id_, "mcp": "tools/call", "tool": m46.TUNNELING + "probe-host-tunnel", "arguments": args}


def requirements() -> list[dict]:
    return [
        req(SPEC, "Removing a tunnel deletes only the CNAMEs that point at it",
            res("moveB", "isError", **{"in": [False, "<absent>"]}),
            a("dnsB", "response.body", matches=RESOLVES),
            res("removeA", "isError", **{"in": [False, "<absent>"]}),
            a("aGone", "stdout", equals="0\n"),
            direct("probeA", "structuredContent.tunnelId", equals=""),
            a("dnsAfter", "response.body", matches=RESOLVES),
            a("pageAfter", "response.status", equals=200),
            a("pageAfter", "response.body", contains=e7.MARKER),
            direct("probeB", "structuredContent.routed", equals=True),
            scenario="A hostname moved to another tunnel: removing the first tunnel deletes its connector and tunnel, "
                     "keeps the CNAME that points at the second, and the site still answers through it"),
        req(SPEC, "Removing a tunnel deletes only the CNAMEs that point at it",
            res("removeB", "isError", **{"in": [False, "<absent>"]}),
            a("dnsGone", "response.json.Answer", absent=True),
            scenario="Removing the tunnel the CNAME points at deletes the CNAME"),
    ]


def journey() -> dict:
    patched = {"HOST": HOST, "TUNNEL": TUNNEL_A, "REL": REL,
               "DOH": e7.DOH.replace(e7.HOST, HOST),
               "TUNNEL_ARGS": tunnel_a(),
               "PROVIDERS": [p if p["id"] != "cloudflare" else
                             {**p, "activate": "cloudflare-activate-tunneling-1.1.0.yaml",
                              "probe": m46.TUNNELING + "probe-host-tunnel",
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
        move = move_steps()
        clean_b = task("cleanB", m46.TUNNELING + "remove-host-tunnel", tunnel_b())
    finally:
        for k, v in saved.items():
            setattr(e7, k, v)
    next(s for s in steps if s["id"] == "tunnelGone")["tool"] = m46.TUNNELING + "probe-host-tunnel"
    next(s for s in steps if s["id"] == "siteRecipe")["arguments"]["content"] = e7.literal(m46.site_recipe())
    next(s for s in steps if s["id"] == "downRecipe")["arguments"]["content"] = e7.literal(m46.teardown_recipe())
    # the move runs while the site serves, before the teardown recipe
    at = next(i for i, s in enumerate(steps) if s["id"] == "downStart")
    steps[at:at] = move
    for r in reqs:
        r["spec"] = m38.archived(r["spec"])
    reqs += requirements()
    inputs = {**e7.INPUTS, "agent": base.AGENT.replace(base.RUST_VERSION, VERSION),
              "hostname": f"{HOST}, a CNAME the Cloudflare provider creates in the owner's opute.io zone, moves to a "
                          "second tunnel and removes",
              "activation": "evidence/e2e/journeys/inputs/cloudflare-activate-tunneling-1.1.0.yaml",
              "candidate": CANDIDATE}
    return base.journey(
        "m51.move",
        "A hostname moved between tunnels (D67): on the 0.7.4 candidate, e2e-7's public site comes up at "
        "e2e-c13-<run> behind tunnel A; a second tunnel B with its own connector takes the hostname, A is removed, "
        "and the CNAME and the site stay on B; removing B deletes the CNAME, and the rest of e2e-7 runs through the "
        "teardown recipe.",
        inputs, reqs, steps, [*clean_b, *cleanup], allow=e7.EFFECTS + e7.PERSIST, persist=e7.PERSIST, minutes=30,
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
