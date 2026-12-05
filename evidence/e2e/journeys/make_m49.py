#!/usr/bin/env python3
"""Write the rerun-after-a-partial-run journey (m49, D65) as JSON.

  python3 evidence/e2e/journeys/make_m49.py

The VM is built from the 0.7.2 candidate (`E2E_VERSION=0.7.2 devvm.py build
--rust-release <candidate>`). Before e2e-7's public site comes up at
e2e-c12-<run>, the site recipe runs once with a guest image that does not
exist: the context is staged and the guest node fails, as a first run that
stops part way does. Then e2e-7's own run is the rerun:

- its context node finds the staged context in place;
- its guest node's preflight read is refused because the guest does not
  exist, so the node creates it instead of failing (gate e2e-rerun);
- every later node applies and the site serves.

Then the rest of e2e-7 runs: the recipe runs again and finds everything in
place, a pod is deleted and comes back, the page serves, and the teardown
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
from make_e2e3a import direct

GATES = ["e2e-rerun"]
VERSION = os.environ.get("E2E_RERUN_VERSION", "0.7.2")
REL = f"/opt/opute-e2e/releases/rust/v{VERSION}"
CANDIDATE = os.environ.get("E2E_RERUN_CANDIDATE", "${PARITY}/e2e/release/rust-0.7.2-rc1")
RERUN_SPEC = "openspec/specs/plan-rerun/spec.md"
N = 12
HOST = m38.host(N)
MISSING_IMAGE = "m49-no-such-image"


def partial_steps() -> list[dict]:
    """The site recipe with a guest image that does not exist: it stages the context, then its guest node fails."""
    return [*e7.recipe_run("partial", e7.SITE, {**e7.site_inputs("partial"), "guestImage": MISSING_IMAGE}, timeout=600),
            # what the partial run left: the staged context, and no guest
            {"id": "partialLeft", "guest": (f"test -f {e7.CONTEXT}/Dockerfile && echo staged; "
                                            f"incus list -f csv -c n | grep -c -x {e7.NAME}; true"),
             "confirms": ["partialStart"]}]


def requirements() -> list[dict]:
    return [
        req(RERUN_SPEC, "A preflight read of a resource that does not exist runs the node's action",
            direct("partial", "structuredContent.status", equals="failed"),
            e7.node("partial", "context", equals="applied"),
            e7.node("partial", "guest", equals="failed"),
            e7.node("partial", "cluster", equals="pending"),
            a("partialLeft", "stdout", equals="staged\n0\n"),
            scenario="A first run stops part way: the context is staged and the guest node fails"),
        req(RERUN_SPEC, "A preflight read of a resource that does not exist runs the node's action",
            direct("up", "structuredContent.status", equals="completed"),
            e7.node("up", "context", equals="satisfied"),
            e7.node("up", "guest", equals="applied"),
            e7.node("up", "cluster", equals="applied"),
            e7.node("up", "tunnel", equals="applied"),
            a("page", "response.status", equals=200),
            scenario="The rerun: the staged context is in place, the guest's preflight finds no guest, so the guest "
                     "node creates it, and every later node applies"),
    ]


def journey() -> dict:
    patched = {"HOST": HOST, "TUNNEL": m38.tunnel_name(N), "REL": REL,
               "DOH": e7.DOH.replace(e7.HOST, HOST),
               "TUNNEL_ARGS": {**e7.TUNNEL_ARGS, "hostname": HOST, "tunnelName": m38.tunnel_name(N)},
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
        partial = partial_steps()
    finally:
        for k, v in saved.items():
            setattr(e7, k, v)
    next(s for s in steps if s["id"] == "tunnelGone")["tool"] = m46.TUNNELING + "probe-host-tunnel"
    next(s for s in steps if s["id"] == "siteRecipe")["arguments"]["content"] = e7.literal(m46.site_recipe())
    next(s for s in steps if s["id"] == "downRecipe")["arguments"]["content"] = e7.literal(m46.teardown_recipe())
    # the partial run goes before e2e-7's first run, which becomes the rerun
    at = next(i for i, s in enumerate(steps) if s["id"] == "upStart")
    steps[at:at] = partial
    # e2e-7 expects its first run to stage the context; here the partial run staged it
    context_up = e7.node("up", "context", equals="applied")
    for r in reqs:
        r["spec"] = m38.archived(r["spec"])
        r["pass"] = [x for x in r["pass"] if x != context_up]
    reqs += requirements()
    inputs = {**e7.INPUTS, "agent": base.AGENT.replace(base.RUST_VERSION, VERSION),
              "hostname": f"{HOST} and a CNAME the Cloudflare provider creates in the owner's opute.io zone and "
                          "removes",
              "activation": "evidence/e2e/journeys/inputs/cloudflare-activate-tunneling-1.1.0.yaml",
              "candidate": CANDIDATE}
    return base.journey(
        "m49.rerun",
        "A rerun after a partial run (D65): on the 0.7.2 candidate, e2e-7's site recipe first runs with a guest image "
        "that does not exist and fails at its guest; e2e-7's own run then finds the staged context in place, creates "
        "the guest its preflight could not read, and brings the public site up at e2e-c12-<run>; the rest of e2e-7 "
        "runs through the teardown recipe.",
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
