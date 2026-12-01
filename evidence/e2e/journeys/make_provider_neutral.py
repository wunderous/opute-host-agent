#!/usr/bin/env python3
"""Write the neutral provider capabilities journey (m46, D62) as JSON.

  python3 evidence/e2e/journeys/make_provider_neutral.py

e2e-7's public site on the live account at e2e-c9-<run>, with the Cloudflare
provider activated by its opt-in recipe that also publishes DNS security,
and the site recipes using the neutral tunneling names. While the site
serves:

- gate e2e-neutral-tunnel: tools/list shows the neutral tunneling operations,
  the cluster names of the local-LLM proxy tools and the DNS security
  operations, and none of the former names; a former name answers as its
  neutral operation does; the two unpublished dispatch names are unknown;
- gate e2e-dns-security: CAA records are set at e2e-c9-<run>.opute.io (a CAA
  set governs only its name and below, so the zone's certificates are
  untouched) and seen from 1.1.1.1 and 8.8.8.8, a second ensure changes
  nothing, a record the agent did not set is refused (made so by setting the
  provider's ownership file aside, then putting it back), a zone the provider
  does not serve and a record type are refused, and removal leaves no CAA
  record; signing is turned on for opute.io (owner answer to Q7), which stays
  pending until the owner adds the DS record at the registrar.

Then the teardown recipe removes the CNAME, the tunnel and the guest, as in
e2e-7. The site's records and tunnels are never named.
"""
from __future__ import annotations

import json
import os

import make_connectors as m38
import make_e2e1 as base
import make_e2e7 as e7
from make_e2e1 import HERE, a, inp, req
from make_e2e3a import call, direct, res, task

GATES = ["e2e-neutral-tunnel", "e2e-dns-security"]
VERSION = os.environ.get("E2E_NEUTRAL_VERSION", "0.6.0")
CANDIDATE = os.environ.get("E2E_NEUTRAL_CANDIDATE", "${PARITY}/e2e/release/rust-0.6.0-rc1")
NAMES_SPEC = "openspec/specs/neutral-provider-tool-names/spec.md"
DNS_SPEC = "openspec/specs/dns-security/spec.md"
N = 9
HOST = m38.host(N)
# CAA records go at a name of their own: the site's name holds the tunnel's proxied CNAME, which resolvers
# answer for any type (m46-r1 saw no CAA there)
CAA_NAME = f"e2e-c9-${{RUN}}-caa.opute.io"
ALIAS = "D62: the former name is a hidden alias, callable but never listed"
ZONE = "opute.io"
DNS = "opute.capability.dns-security."
TUNNELING = "opute.capability.tunneling."
STATE = "/home/opute/.local/state/opute/providers/com.opute.cloudflare/dns-security"
OWNED = f"{STATE}/{ZONE}/{CAA_NAME}.json"
FORMER = ["ensure_cloudflared_tunnel", "get_cloudflare_tunnel_status", "probe_host_exposure",
          "remove_local_llm_cloudflared_tunnel", "remove_host_exposure", "install_cloudflared_connector",
          "delete_cloudflared_connector", "ensure_local_llm_k3s_proxy", "remove_local_llm_k3s_proxy"]
NEUTRAL = [TUNNELING + op for op in ("ensure-host-tunnel", "probe-host-tunnel", "remove-host-tunnel",
                                     "install-kubernetes-connector", "delete-kubernetes-connector")] + [
    "ensure_local_llm_cluster_proxy", "remove_local_llm_cluster_proxy"]
DNS_OPS = [DNS + op for op in ("ensure-caa-records", "get-caa-records", "remove-caa-records", "ensure-signing",
                               "get-signing-status")]
ISSUERS = ["letsencrypt.org", "pki.goog"]
IODEF = "mailto:security@opute.io"
CANDIDATE_FILES = {"candidate": inp(CANDIDATE + "/host-agent-linux-x64.gz"),
                   "providerK3s": inp(CANDIDATE + "/opute-provider-k3s-linux-x64"),
                   "providerCloudflare": inp(CANDIDATE + "/opute-provider-cloudflare-linux-x64")}
# Assertion values are not expanded, so the run's hostname is matched by pattern.
HOST_PATTERN = r"^e2e-c9-[a-z0-9-]+\.opute\.io$"


M46 = e7.REPO / "evidence/m46"


def site_recipe() -> str:
    """The m20 site recipe on neutral tunneling names (evidence/m46; the m20 file stays as earlier gates ran it)."""
    return (M46 / "minimal-site.recipe.yaml").read_text()


def teardown_recipe() -> str:
    return (M46 / "minimal-site-teardown.recipe.yaml").read_text().replace("__GUEST_NAME__", e7.NAME)


def recipe_files() -> dict[str, str]:
    return {e7.SITE: site_recipe(), e7.DOWN: teardown_recipe(), e7.NESTED: e7.nested_recipe()}


def doh(resolver: str) -> str:
    return {"cloudflare": "https://cloudflare-dns.com/dns-query", "google": "https://dns.google/resolve"}[resolver] \
        + f"?name={CAA_NAME}&type=CAA"


def caa_seen(id_: str, resolver: str, present: bool, confirms: list[str]) -> dict:
    """A public resolver's CAA answer for the name, polled until it holds (present) or lacks the records."""
    until = '"type": ?257' if present else '^(?![\\s\\S]*"type": ?257)'
    return {"id": id_, "fetch": doh(resolver), "headers": {"Accept": "application/dns-json"},
            "until": {"path": "response.body", "matches": until}, "retryTimeout": 420, "interval": 15,
            "confirms": confirms}


def listing() -> str:
    """Which of the former, neutral and DNS security names tools/list shows."""
    groups = {"former": FORMER, "neutral": NEUTRAL, "dns": DNS_OPS}
    return ("python3 -c 'import sys, json; sys.path.insert(0, \"/opt/opute-e2e/guest\"); import mcpwire\n"
            "r = mcpwire.mcp(3014, sys.argv[1], \"tools/list\")\n"
            "names = {t[\"name\"] for t in ((r.get(\"body\") or {}).get(\"result\") or {}).get(\"tools\") or []}\n"
            f"groups = {json.dumps(groups)}\n"
            "print(json.dumps({k: sorted(n for n in v if n in names) for k, v in groups.items()}, sort_keys=True))' "
            "'${TOKEN}'")


def caa(**extra) -> dict:
    return {"zone": ZONE, "name": CAA_NAME, **extra}


def neutral_steps(args: dict) -> list[dict]:
    # the site recipe's tunnel node, as recorded: an ensure finds its tunnel and connector in place (D57)
    recipe = {**args, "manageHostConnector": True}
    return [
        {"id": "listing", "guest": listing(), "confirms": ["upStart"]},
        call("formerStatus", "get_cloudflare_tunnel_status", args, hiddenAlias=ALIAS),
        call("neutralStatus", TUNNELING + "probe-host-tunnel", args),
        *task("formerEnsure", "ensure_cloudflared_tunnel", recipe),
        call("formerEnsureRead", TUNNELING + "probe-host-tunnel", args, confirms=["formerEnsure"]),
        call("deadCreate", "create_cloudflare_tunnel", args),
        call("deadDelete", "delete_cloudflare_tunnel", args),
    ]


def dns_steps() -> list[dict]:
    return [
        call("signingBefore", DNS + "get-signing-status", {"zone": ZONE}),
        call("caaBefore", DNS + "get-caa-records", caa()),
        *task("caaSet", DNS + "ensure-caa-records", caa(issuers=ISSUERS, iodef=IODEF)),
        call("caaRead", DNS + "get-caa-records", caa()),
        {"id": "caaSettle", "guest": "sleep 20; echo settled", "confirms": ["caaSet"]},
        caa_seen("caaCloudflare", "cloudflare", True, ["caaSet"]),
        caa_seen("caaGoogle", "google", True, ["caaSet"]),
        *task("caaAgain", DNS + "ensure-caa-records", caa(issuers=ISSUERS, iodef=IODEF)),
        call("caaAgainRead", DNS + "get-caa-records", caa(), confirms=["caaAgain"]),
        # the agent's ownership file set aside: the records are now ones the agent did not set
        {"id": "ownedAside", "guest": f"mv {OWNED} {OWNED}.aside && echo aside", "confirms": ["caaSet"]},
        *task("caaForeign", DNS + "ensure-caa-records", caa(issuers=["letsencrypt.org"])),
        *task("removeForeign", DNS + "remove-caa-records", caa()),
        call("caaForeignRead", DNS + "get-caa-records", caa()),
        {"id": "ownedBack", "guest": f"mv {OWNED}.aside {OWNED} && echo back", "confirms": ["ownedAside"]},
        *task("otherZone", DNS + "ensure-caa-records", {"zone": "example.com", "issuers": ISSUERS}),
        *task("recordType", DNS + "ensure-caa-records", caa(issuers=ISSUERS, type="MX")),
        *task("caaRemove", DNS + "remove-caa-records", caa()),
        call("caaAfter", DNS + "get-caa-records", caa()),
        {"id": "ownedGone", "guest": f"test -e {OWNED} && echo kept || echo gone", "confirms": ["caaRemove"]},
        caa_seen("caaGoneCloudflare", "cloudflare", False, ["caaRemove"]),
        caa_seen("caaGoneGoogle", "google", False, ["caaRemove"]),
        # Q7: signing on for the zone itself; pending until the owner adds the DS record at the registrar
        *task("signing", DNS + "ensure-signing", {"zone": ZONE}),
        call("signingAfter", DNS + "get-signing-status", {"zone": ZONE}, confirms=["signing"]),
        *task("signingAgain", DNS + "ensure-signing", {"zone": ZONE}),
        call("signingFinal", DNS + "get-signing-status", {"zone": ZONE}, confirms=["signingAgain"]),
    ]


def neutral_requirements() -> list[dict]:
    return [
        req(NAMES_SPEC, "Tunneling operations are published under neutral names only",
            a("listing", "json.former", equals=[]),
            a("listing", "json.neutral", equals=sorted(NEUTRAL)),
            scenario="The catalog with the Cloudflare provider active: the neutral tunneling operations and the "
                     "cluster-named proxy tools are listed, and none of the former names"),
        req(NAMES_SPEC, "A provider operation can be a hidden, deprecated alias",
            direct("formerStatus", "isError", **{"in": [False, "<absent>"]}),
            direct("neutralStatus", "isError", **{"in": [False, "<absent>"]}),
            direct("neutralStatus", "structuredContent.routed", equals=True),
            direct("formerStatus", "structuredContent.routed", equals=True),
            direct("formerStatus", "structuredContent", equalsStep={
                "step": "neutralStatus", "path": "response.body.result.structuredContent"}),
            res("formerEnsure", "isError", **{"in": [False, "<absent>"]}),
            res("formerEnsure", "structuredContent.hostname", matches=HOST_PATTERN),
            res("formerEnsure", "structuredContent.tunnelId", equalsStep={
                "step": "neutralStatus", "path": "response.body.result.structuredContent.tunnelId"}),
            direct("formerEnsureRead", "isError", **{"in": [False, "<absent>"]}),
            direct("formerEnsureRead", "structuredContent", equalsStep={
                "step": "neutralStatus", "path": "response.body.result.structuredContent"}),
            scenario="A call by an alias: the former names answer as the neutral operation does, for a read and "
                     "for a task-aware ensure that finds the tunnel in place"),
        req(NAMES_SPEC, "Tunneling operations are published under neutral names only",
            a("deadCreate", "response.body.error.code", equals=-32602),
            a("deadCreate", "response.body.error.message", contains="unknown tool"),
            a("deadDelete", "response.body.error.code", equals=-32602),
            scenario="An unpublished dispatch name: create_cloudflare_tunnel and delete_cloudflare_tunnel are "
                     "unknown tools"),
    ]


def caa_values(step: str) -> dict:
    return direct(step, "structuredContent.records", equals=[
        {"flags": 0, "setByAgent": True, "tag": "iodef", "value": IODEF},
        {"flags": 0, "setByAgent": True, "tag": "issue", "value": "letsencrypt.org"},
        {"flags": 0, "setByAgent": True, "tag": "issue", "value": "pki.goog"}])


def dns_requirements() -> list[dict]:
    return [
        req(DNS_SPEC, "The DNS security capability sets CAA records and DNSSEC only",
            a("listing", "json.dns", equals=sorted(DNS_OPS)),
            res("otherZone", "isError", equals=True),
            res("otherZone", "content[0].text", contains="zone \"example.com\" is not served by this provider; it "
                                                         "serves \"opute.io\""),
            res("recordType", "isError", equals=True),
            res("recordType", "content[0].text", contains="does not take \"type\""),
            scenario="A zone the provider doesn't serve, and an argument outside the schema, are refused before "
                     "anything is read or changed"),
        req(DNS_SPEC, "CAA records the agent did not set are never replaced",
            direct("caaBefore", "structuredContent.records", equals=[]),
            res("caaSet", "isError", **{"in": [False, "<absent>"]}),
            res("caaSet", "structuredContent.changed", equals=True),
            caa_values("caaRead"),
            a("caaCloudflare", "response.body", contains="letsencrypt.org"),
            a("caaGoogle", "response.body", contains="pki.goog"),
            res("caaAgain", "structuredContent.changed", equals=False),
            caa_values("caaAgainRead"),
            scenario="The same input twice: the records are set, seen from 1.1.1.1 and 8.8.8.8, and a second "
                     "ensure changes nothing"),
        req(DNS_SPEC, "CAA records the agent did not set are never replaced",
            a("ownedAside", "stdout", equals="aside\n"),
            res("caaForeign", "isError", equals=True),
            res("caaForeign", "content[0].text", contains="has CAA records the agent did not set"),
            res("caaForeign", "content[0].text", contains="0 issue \"pki.goog\""),
            res("removeForeign", "isError", equals=True),
            res("removeForeign", "content[0].text", contains="does not remove them"),
            direct("caaForeignRead", "structuredContent.records[0].setByAgent", equals=False),
            direct("caaForeignRead", "structuredContent.records[2].value", equals="pki.goog"),
            a("ownedBack", "stdout", equals="back\n"),
            res("caaRemove", "isError", **{"in": [False, "<absent>"]}),
            res("caaRemove", "structuredContent.changed", equals=True),
            direct("caaAfter", "structuredContent.records", equals=[]),
            a("ownedGone", "stdout", equals="gone\n"),
            a("caaGoneCloudflare", "response.json.Answer", absent=True),
            a("caaGoneGoogle", "response.json.Answer", absent=True),
            scenario="A foreign CAA record: with the agent's ownership file set aside, ensure and remove are refused "
                     "naming the records and nothing changes; with it back, removal deletes the records and forgets "
                     "the set"),
        req(DNS_SPEC, "DNSSEC status names the registrar step",
            direct("signingBefore", "structuredContent.status", **{"in": ["off", "pending", "active"]}),
            res("signing", "isError", **{"in": [False, "<absent>"]}),
            res("signing", "structuredContent.status", **{"in": ["pending", "active"]}),
            direct("signingAfter", "structuredContent.status", **{"in": ["pending", "active"]}),
            direct("signingAfter", "structuredContent.ds.record", matches=r"^opute\.io\. IN DS \d+ \d+ \d+ [0-9A-F]+$"),
            res("signingAgain", "structuredContent.changed", equals=False),
            direct("signingFinal", "structuredContent.status", equalsStep={
                "step": "signingAfter", "path": "response.body.result.structuredContent.status"}),
            scenario="Signing on before the registrar has the DS record: ensure-signing reports pending (or active, "
                     "if the owner already added it) with the DS record, and a second call changes nothing"),
    ]


def journey() -> dict:
    patched = {"REL": f"/opt/opute-e2e/releases/rust/v{VERSION}", "HOST": HOST, "TUNNEL": m38.tunnel_name(N),
               "DOH": e7.DOH.replace(e7.HOST, HOST),
               "TUNNEL_ARGS": {**e7.TUNNEL_ARGS, "hostname": HOST, "tunnelName": m38.tunnel_name(N)},
               "PROVIDERS": [p if p["id"] != "cloudflare" else
                             {**p, "activate": "cloudflare-activate-dns-security.yaml",
                              "probe": DNS + "ensure-caa-records",
                              "descriptor": {**p["descriptor"], "capabilities": [
                                  *p["descriptor"]["capabilities"],
                                  {"id": "opute.capability.dns-security.v1", "version": 1}]}}
                             for p in e7.PROVIDERS],
               "recipe_files": recipe_files, "teardown_recipe": teardown_recipe}
    saved = {k: getattr(e7, k) for k in patched}
    for k, v in patched.items():
        setattr(e7, k, v)
    try:
        steps, reqs, cleanup = e7.steps(), e7.requirements(), e7.cleanup()
        tunnel_args = e7.TUNNEL_ARGS
    finally:
        for k, v in saved.items():
            setattr(e7, k, v)
    next(s for s in steps if s["id"] == "tunnelGone")["hiddenAlias"] = ALIAS
    next(s for s in steps if s["id"] == "siteRecipe")["arguments"]["content"] = e7.literal(site_recipe())
    next(s for s in steps if s["id"] == "downRecipe")["arguments"]["content"] = e7.literal(teardown_recipe())
    install = next(s for s in steps if s["id"] == "cloudflareInstall")
    install["arguments"]["mode"] = "activate-dns-security"
    at = next(i for i, s in enumerate(steps) if s["id"] == "leaks")
    steps[at:at] = neutral_steps(tunnel_args) + dns_steps()
    for r in reqs:
        r["spec"] = m38.archived(r["spec"])
    reqs += neutral_requirements() + dns_requirements()
    cleanup[0:0] = [
        {"id": "cleanOwned", "guest": f"test -e {OWNED}.aside && mv {OWNED}.aside {OWNED}; true"},
        *task("cleanCaa", DNS + "remove-caa-records", caa()),
    ]
    cleanup.append({"id": "cleanState", "guest": f"rm -rf {STATE}"})
    inputs = {**e7.INPUTS, "agent": base.AGENT.replace(base.RUST_VERSION, VERSION),
              "hostname": f"{HOST}, a CNAME and CAA records the Cloudflare provider creates in the owner's opute.io "
                          "zone and removes",
              "zone": "opute.io: signing turned on (owner answer to Q7); the DS record is the owner's registrar step",
              "activation": "evidence/e2e/journeys/inputs/cloudflare-activate-dns-security.yaml, mode "
                            "activate-dns-security",
              "files": {**e7.FILES, **CANDIDATE_FILES}}
    j = base.journey(
        "m46.provider",
        "Neutral provider capabilities (D62) on the live account: e2e-7's public site at e2e-c9-<run> with the site "
        "recipes on neutral tunneling names and the Cloudflare provider activated with DNS security; the catalog "
        "lists only neutral names, former names answer as aliases, CAA records are set, refused over a foreign "
        "record and removed at the run's name, signing is turned on for opute.io, and the teardown recipe removes "
        "the CNAME, the tunnel and the guest.",
        inputs, reqs, steps, cleanup, allow=e7.EFFECTS + e7.PERSIST, persist=e7.PERSIST, minutes=30, gate=GATES[0],
        optional={**e7.OPTIONAL,
                  "system/units/packagekit.service": "PackageKit's unit appears only when apt's hook starts it"})
    return j


def main() -> None:
    j = journey()
    (HERE / f"{j['id']}.json").write_text(json.dumps(j, indent=1, sort_keys=True) + "\n")
    print(j["id"], len(j["steps"]), "steps")


if __name__ == "__main__":
    os.chdir(e7.REPO)
    main()
