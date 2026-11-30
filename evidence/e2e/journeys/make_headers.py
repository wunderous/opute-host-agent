#!/usr/bin/env python3
"""Write the security headers journey (m44, D61, gate e2e-headers) as JSON.

  python3 evidence/e2e/journeys/make_headers.py

e2e-7's public site on the live account, with the hostname e2e-c8-<run> and
the recipe's domain node asking for securityHeaders baseline. While the site
serves:

- a visitor's fetch over verified TLS carries HSTS, nosniff, Referrer-Policy
  and frame-ancestors, and Traefik's own response has no Server header;
- a middleware of the headers name that the agent did not create is refused
  and left as it was, and baseline with the nginx class is refused before any
  Ingress is applied;
- configured again with none, the agent's middleware is deleted and the
  origin's Server header and no HSTS come back;
- configured with baseline again and then removed, the Ingress and the
  agent's middleware are both gone.

Then the teardown recipe removes the CNAME, the tunnel and the guest, as in
e2e-7. The hostname is e2e-c8-<run>.opute.io; the site's records and tunnels
are never named.
"""
from __future__ import annotations

import json
import os

import make_connectors as m38
import make_e2e1 as base
import make_e2e7 as e7
from make_e2e1 import HERE, a, inp, req
from make_e2e3a import res, task

GATE = "e2e-headers"
VERSION = os.environ.get("E2E_HEADERS_VERSION", "0.5.9")
CANDIDATE = os.environ.get("E2E_HEADERS_CANDIDATE", "${PARITY}/e2e/release/rust-0.5.9-rc2")
SPEC = "openspec/specs/service-exposure/spec.md"
RULE = "A published service domain can carry security headers"
N = 8
HOST = m38.host(N)
PROBE = "python3 /opt/opute-e2e/guest/headersprobe.py"
KUBECTL = f"incus exec {e7.NAME} -- k3s kubectl"
SELECTOR = ("app.kubernetes.io/managed-by=opute-host-agent,app.kubernetes.io/component=security-headers,"
            "app.kubernetes.io/instance=" + HOST)
# Assertion values are not expanded, so the run's hostname is matched by pattern.
HOST_PATTERN = r"e2e-c8-[a-z0-9-]+\.opute\.io"
# the agent's middleware: the Ingress name with no dot left (m44-r1)
MIDDLEWARE_NAME = r"^e2e-c8-[a-z0-9-]+-opute-io-security-headers$"


def objects(count: int, ingress: bool) -> str:
    """The middlewares guest step's output: the agent's middleware count, then the site's Ingress if present."""
    return f"^{count}\\n" + (f"ingress\\.networking\\.k8s\\.io/{HOST_PATTERN}\\n" if ingress else "") + "$"
FOREIGN = "e2e-foreign"
DOMAIN_LINE = "hostname: '${vars.inputs.hostname}', serviceName: site, servicePort: 80}"
CANDIDATE_FILES = {"candidate": inp(CANDIDATE + "/host-agent-linux-x64.gz"),
                   "providerK3s": inp(CANDIDATE + "/opute-provider-k3s-linux-x64"),
                   "providerCloudflare": inp(CANDIDATE + "/opute-provider-cloudflare-linux-x64")}
FILES = {"headersprobe": inp("${REPO}/evidence/e2e/guest-tools/headersprobe.py")}
HSTS = "max-age=31536000"
CSP = "frame-ancestors 'self'"


def site_recipe() -> str:
    """The m20 site recipe with its domain node asking for the baseline headers."""
    text = (e7.M20 / "minimal-site.recipe.yaml").read_text()
    assert text.count(DOMAIN_LINE) == 1
    return text.replace(DOMAIN_LINE, DOMAIN_LINE[:-1] + ", securityHeaders: baseline}")


E7_RECIPE_FILES = e7.recipe_files


def recipe_files() -> dict[str, str]:
    return {**E7_RECIPE_FILES(), e7.SITE: site_recipe()}


def domain(headers: str, **extra) -> dict:
    """The recipe's domain node arguments, for direct calls."""
    return {"uri": e7.CLUSTER, "namespace": "site", "ingressName": HOST, "ingressClass": "traefik",
            "hostname": HOST, "serviceName": "site", "servicePort": 80, "securityHeaders": headers, **extra}


def probe(id_: str, wait: str, public: bool, confirms: list[str]) -> dict:
    where = f"--url https://{HOST}/" if public else f"--instance {e7.NAME} --host {HOST}"
    return {"id": id_, "guest": f"{PROBE} {where} --wait {wait}", "timeout": 240, "confirms": confirms}


def middlewares(id_: str, confirms: list[str]) -> dict:
    """The agent's middlewares for the site's Ingress, then the Ingresses in the namespace."""
    return {"id": id_, "confirms": confirms, "guest": (
        f"{KUBECTL} -n site get middlewares.traefik.io -l {SELECTOR} -o name | wc -l; "
        f"{KUBECTL} -n site get ingress -o name | sort")}


FOREIGN_MANIFEST = (
    "apiVersion: traefik.io/v1alpha1\nkind: Middleware\nmetadata:\n  name: e2e-foreign-security-headers\n"
    "  namespace: site\nspec:\n  headers:\n    customResponseHeaders:\n      X-E2e-Owner: foreign\n")


def header_steps() -> list[dict]:
    return [
        {"id": "probeCopy", "copy": "headersprobe", "to": "/opt/opute-e2e/guest/headersprobe.py"},
        probe("onPublic", "present", True, ["upStart"]),
        probe("onOrigin", "present", False, ["upStart"]),
        middlewares("onObjects", ["upStart"]),
        # Traefik's own log: no error names the agent's middleware (m44-r1: a dotted name disabled the router)
        {"id": "traefikErrors", "confirms": ["upStart"], "guest": (
            f"{KUBECTL} -n kube-system logs deploy/traefik --tail=-1 | grep -i -E 'level=error|ERR' | "
            "grep -c -i 'security-headers'; true")},
        # a middleware of the headers name the agent did not create
        {"id": "plantForeign", "guest": f"printf '%s' '{FOREIGN_MANIFEST}' | {KUBECTL} apply -f - >/dev/null && echo planted"},
        *task("foreign", "configure_service_domain", {**domain("baseline"), "ingressName": FOREIGN}),
        {"id": "foreignKept", "confirms": ["foreign"], "guest": (
            f"{KUBECTL} -n site get middlewares.traefik.io e2e-foreign-security-headers "
            "-o jsonpath='{.metadata.labels}|{.spec.headers.customResponseHeaders.X-E2e-Owner}'; echo; "
            f"{KUBECTL} -n site get ingress {FOREIGN} --ignore-not-found -o name | wc -l")},
        *task("nginx", "configure_service_domain", {**domain("baseline"), "ingressName": "e2e-nginx",
                                                    "ingressClass": "nginx"}),
        {"id": "nginxNothing", "confirms": ["nginx"],
         "guest": f"{KUBECTL} -n site get ingress e2e-nginx --ignore-not-found -o name | wc -l"},
        # configured again with none: the agent's middleware goes, the origin's own headers come back
        *task("off", "configure_service_domain", domain("none")),
        probe("offOrigin", "absent", False, ["off"]),
        middlewares("offObjects", ["off"]),
        # baseline again, then removed: the Ingress and the agent's middleware are both gone
        *task("onAgain", "configure_service_domain", domain("baseline")),
        middlewares("onAgainObjects", ["onAgain"]),
        *task("remove", "remove_service_domain", {k: v for k, v in domain("none").items()
                                                  if k in ("uri", "namespace", "ingressName")}),
        middlewares("removedObjects", ["remove"]),
        {"id": "unplant", "confirms": ["plantForeign"],
         "guest": f"{KUBECTL} -n site delete middlewares.traefik.io e2e-foreign-security-headers >/dev/null && echo removed"},
    ]


def header_requirements() -> list[dict]:
    public, origin = "onPublic", "onOrigin"
    return [
        req(SPEC, RULE,
            node_applied("up", "domain"),
            a(public, "json.status", equals=200),
            a(public, "json.headers.strict-transport-security", equals=HSTS),
            a(public, "json.headers.x-content-type-options", equals="nosniff"),
            a(public, "json.headers.referrer-policy", equals="strict-origin-when-cross-origin"),
            a(public, "json.headers.content-security-policy", equals=CSP),
            a(origin, "json.status", equals=200),
            a(origin, "json.headers.strict-transport-security", equals=HSTS),
            a(origin, "json.headers.content-security-policy", equals=CSP),
            a(origin, "json.headers.server", absent=True),
            a("onObjects", "stdout", matches=objects(1, True)),
            a("traefikErrors", "stdout", equals="0\n"),
            scenario="Baseline headers on a published hostname: the site recipe's domain node asks for baseline; a "
                     "visitor's fetch over verified TLS carries HSTS, nosniff, Referrer-Policy and frame-ancestors, "
                     "and Traefik's response carries no Server header"),
        req(SPEC, RULE,
            a("plantForeign", "stdout", equals="planted\n"),
            res("foreign", "isError", equals=True),
            res("foreign", "content[0].text",
                   contains="middleware site/e2e-foreign-security-headers exists and is not managed by this agent for Ingress "
                            "e2e-foreign"),
            a("foreignKept", "stdout", equals="|foreign\n0\n"),
            scenario="A foreign middleware is never taken over: the call is refused naming it, the middleware keeps "
                     "its header and no label, and no Ingress is applied"),
        req(SPEC, RULE,
            res("nginx", "isError", equals=True),
            res("nginx", "content[0].text",
                   contains="securityHeaders baseline needs the traefik ingress class; nginx is not supported"),
            a("nginxNothing", "stdout", equals="0\n"),
            scenario="Unsupported ingress class fails closed: baseline with the nginx class is refused and no Ingress "
                     "is applied"),
        req(SPEC, RULE,
            res("off", "isError", **{"in": [False, "<absent>"]}),
            res("off", "structuredContent.securityHeaders", equals="none"),
            a("offOrigin", "json.status", equals=200),
            a("offOrigin", "json.headers.strict-transport-security", absent=True),
            a("offOrigin", "json.headers.server", matches="^nginx"),
            a("offObjects", "stdout", matches=objects(0, True)),
            res("onAgain", "structuredContent.middleware", matches=MIDDLEWARE_NAME),
            a("onAgainObjects", "stdout", matches=objects(1, True)),
            res("remove", "isError", **{"in": [False, "<absent>"]}),
            a("removedObjects", "stdout", equals="0\n"),
            a("unplant", "stdout", equals="removed\n"),
            scenario="Turning the headers off and removing the domain: configured with none, the agent's middleware "
                     "is deleted and the origin's Server header returns without HSTS; configured with baseline again "
                     "and removed, neither the Ingress nor the agent's middleware is left"),
    ]


def node_applied(step: str, node_id: str) -> dict:
    return e7.node(step, node_id, equals="applied")


def journey() -> dict:
    patched = {"REL": f"/opt/opute-e2e/releases/rust/v{VERSION}", "HOST": HOST, "TUNNEL": m38.tunnel_name(N),
               "DOH": e7.DOH.replace(e7.HOST, HOST),
               "TUNNEL_ARGS": {**e7.TUNNEL_ARGS, "hostname": HOST, "tunnelName": m38.tunnel_name(N)},
               "recipe_files": recipe_files}
    saved = {k: getattr(e7, k) for k in patched}
    for k, v in patched.items():
        setattr(e7, k, v)
    try:
        steps, reqs, cleanup = e7.steps(), e7.requirements(), e7.cleanup()
    finally:
        for k, v in saved.items():
            setattr(e7, k, v)
    site = next(s for s in steps if s["id"] == "siteRecipe")
    site["arguments"]["content"] = e7.literal(site_recipe())
    at = next(i for i, s in enumerate(steps) if s["id"] == "leaks")
    steps[at:at] = header_steps()
    for r in reqs:
        r["spec"] = m38.archived(r["spec"])
    reqs += header_requirements()
    cleanup.append({"id": "cleanProbe", "guest": "rm -f /opt/opute-e2e/guest/headersprobe.py"})
    inputs = {**e7.INPUTS, "agent": base.AGENT.replace(base.RUST_VERSION, VERSION),
              "hostname": f"{HOST}, a CNAME the Cloudflare provider creates in the owner's opute.io zone and removes",
              "recipe": "evidence/m20/minimal-site.recipe.yaml with securityHeaders baseline on its domain node",
              "files": {**e7.FILES, **FILES, **CANDIDATE_FILES}}
    return base.journey(
        "m44.headers",
        "Security headers on a published service domain (D61) on the live account: e2e-7's public site at "
        "e2e-c8-<run> with securityHeaders baseline; a visitor's fetch and Traefik's own response carry the "
        "headers, a foreign middleware and the nginx class are refused, none and removal delete the agent's "
        "middleware, and the teardown recipe removes the CNAME, the tunnel and the guest.",
        inputs, reqs, steps, cleanup, allow=e7.EFFECTS + e7.PERSIST, persist=e7.PERSIST, minutes=30, gate=GATE,
        optional=e7.OPTIONAL)


def main() -> None:
    j = journey()
    (HERE / f"{j['id']}.json").write_text(json.dumps(j, indent=1, sort_keys=True) + "\n")
    print(j["id"], len(j["steps"]), "steps")


if __name__ == "__main__":
    os.chdir(e7.REPO)
    main()
