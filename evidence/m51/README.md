# m51: axiom.opute.io in the minimal site's cluster, and a tunnel teardown that keeps a moved CNAME (D67)

On 2026-12-06 the owner set two rules for opute.io and its subdomains:
- they are brought up and changed only through Host Agent commands, as a real user would;
- a gap found in the Host Agent is fixed in the Host Agent, following its architecture guide, never worked around.

## Why axiom.opute.io moves

m49 served axiom.opute.io by running the minimal site recipe a second time with another name. That recipe creates a
guest, its K3s cluster and its registry before the site, so the page got a whole guest of its own, `axiom-k1`. The
guest used about 2 GiB to serve a 3 MiB nginx pod: k3s-server, containerd, Traefik, CoreDNS, metrics-server, the
storage provisioner and a registry, all duplicated. www.opute.io already shows the intended layout: a namespace in
`minimal-k1`, added by a recipe that takes an existing cluster.

- [`static-site.recipe.yaml`](static-site.recipe.yaml) 1.0.0 adds one owner's static page to an existing cluster: its
  context staged and built into the cluster's registry, a Deployment and Service per version in its own namespace, an
  Ingress with the D61 baseline headers, and its own tunnel with the connector in `<namespace>-tunnel`.
- `sitelib.axiom_site` now runs it into namespace `axiom` of `minimal-k1`, so `site-restore.py` builds one cluster.

## The gap (D67)

Removing a dedicated tunnel deleted the CNAME at each of its hostnames whatever it pointed at. Moving a hostname to a
new tunnel (whose ensure points the CNAME at itself) and then removing the old tunnel left the hostname without a
CNAME. The only way around it was to remove the old tunnel first and take axiom.opute.io down until the new one was
ensured. Under the owner's rule the agent was fixed instead:
[`tunnel-teardown-own-cname`](../../openspec/changes/archive/2026-12-05-tunnel-teardown-own-cname/proposal.md).

## Evidence

- **Failing first: run `m51-before`,** journey `m51.move` on the 0.7.2 agent (`rust-0.7.2-rc1`), an earlier draft of
  the journey that checked the hostname by a type CNAME query. The site came up at `e2e-c13-m51-before.opute.io`;
  tunnel B's ensure succeeded; removing tunnel A succeeded and took the hostname's record with it: `pageAfter` failed
  for 3 minutes with "No address associated with hostname". That is the defect. The draft's other failures were the
  journey's own: a proxied CNAME never answers a CNAME query (the journey now asks for type A), it expected the
  teardown recipe's tunnel node to be satisfied (it applies), and the preflight restore differed from the baseline by
  `modules/tls` (below).
- **Gate `e2e-tunnel-move`, run `m51-r1`.** The candidate is `rust-0.7.4-rc1`, built from `2cb69c7a0`, on a dev VM
  built with the provisioning fix below (its preflight restore matched the baseline). The journey ran in 6 min 55 s:
  - e2e-7's site came up at `e2e-c13-m51-r1.opute.io` behind tunnel A;
  - tunnel B's ensure took the hostname, and it still resolved;
  - removing tunnel A deleted A's connector (no Deployment left in `cloudflare-connector`) and A's tunnel (its probe
    names no tunnel), kept the record, and the page answered over verified TLS through B, whose probe was routed;
  - removing B deleted the record; the teardown recipe removed the rest and the guest.
- **Repo checks.** `make fuzz`, `rust-check`, `rust-suites`, `e2e-test` and `spec-validate` pass.

## The tls module after a restore (harness)

Asked to fix this at its source too (owner, 2026-12-06), the module load was traced with the kernel's
`module:module_request` event from the first SSH login after a restore: `check-new-release` asked for `tcp-ulp-tls`.
That is Ubuntu's release-upgrade check, run by the login banner (`/etc/update-motd.d/91-release-upgrade`) once its
daily stamp is stale, which it always is in a restored snapshot; it calls Ubuntu over HTTPS with kernel TLS. A plain
reboot, with a fresh stamp, loads nothing. It is not the Host Agent: restarting the agent, `tools/list`, Incus and the
state capture each loaded nothing. `devvm.py` now provisions `Prompt=never` in
`/etc/update-manager/release-upgrades`; with it the check loads nothing, with the stock `Prompt=lts` it loads `tls`.
The same restore error is in `m30-before`.

## The move

[`axiom-move.py`](axiom-move.py), on the site VM once it runs 0.7.4:
1. the static site recipe serves the page from `minimal-k1` and points axiom.opute.io at tunnel `site-axiom-opute-io`;
2. the old tunnel `axiom-opute-io` and its connector in `axiom-k1` are removed, and the CNAME stays;
3. `delete_vm` deletes `axiom-k1`;
4. every site answers.

## Release

- **GitHub.** Release [`v0.7.4`](https://github.com/wunderous/opute-host-agent/releases/tag/v0.7.4) targets `2cb69c7a0`
  and carries the candidate's 9 files.
- **host-agents.** [#70](https://github.com/wunderous/host-agents/pull/70) pins them in `release/v0.7.4.json`, tag
  `v0.7.4` on its merge `25ddc4a`; Publish run 47606975384 passed its canary first time; npm `latest` is 0.7.4; MCP
  Registry run 47607292606 marks 0.7.4 latest. [#71](https://github.com/wunderous/host-agents/pull/71) promotes the site
  catalog (merge `0f9b754`, site image run 47607433072).
- **Site VM.** Rebuilt on 0.7.4 (the 0.7.2 VM is kept in `.parity/retired/site-vm-0.7.2`), the sites down from
  04:18:02 to 04:24:05 UTC: `site-restore.py --sha 0f9b754…` brought minimal.opute.io up in `minimal-k1`, axiom.opute.io
  in namespace `axiom` of the same cluster by the static site recipe (tunnel `site-axiom-opute-io`), and www.opute.io
  and opute.io; all four answered 200 and the apex mail records were unchanged.
- **The move.** `axiom-move.py` then found the axiom site in place (every node satisfied), removed the old tunnel
  `axiom-opute-io` (`deleted: true`; its connector had gone with the 0.7.2 VM), and the CNAME stayed on the new tunnel
  (D67 in production): axiom.opute.io answered 200 with the D61 headers. `axiom-k1` does not exist on the rebuilt VM.
- **After.** By the agent's read tools: one guest (`minimal-k1`); the old tunnel is gone and the new one routed; the
  site VM uses 1.38 GB of memory (about 2.1 GB with `axiom-k1`), 6.9 GB available.
