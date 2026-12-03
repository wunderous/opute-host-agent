# m46: neutral provider tool names and a DNS security capability (D62)

Goal (2026-12-01): the owner accepted the plan in
[`neutral-provider-capabilities`](../../openspec/changes/archive/2026-11-30-neutral-provider-capabilities/proposal.md)
with every question answered as recommended, and asked for it to be completed. Recorded as D62. The same day the
owner amended it: "Assume opute has no user so far besides us so breaking changes that are for the better are fine",
so the former names are removed rather than aliased, and the default activation publishes DNS security.

## What changed

| Part | Code |
| --- | --- |
| The Cloudflare provider's seven former tunneling names are no longer operations, and `create_cloudflare_tunnel` and `delete_cloudflare_tunnel` are no longer dispatched: each is `unknown tool`. | `providers/cloudflare/mod.rs` |
| `ensure_local_llm_cluster_proxy` and `remove_local_llm_cluster_proxy` are published; the K3s names are D19 aliases. The standalone catalog revision is re-pinned. | `catalog/neutral-names.json`, `builtin.rs`, `parity-manifest.json` |
| `opute.capability.dns-security.v1`: five operations (`ensure-caa-records`, `get-caa-records`, `remove-caa-records`, `ensure-signing`, `get-signing-status`), resource kind `dns-zone`, provider-neutral behind `ZoneApi`. The provider keeps the CAA set it wrote per name and refuses while a record outside it exists. | `providers/dns_security.rs`, its 11 tests |
| The Cloudflare provider implements `ZoneApi` for the zone `CLOUDFLARE_ZONE_ID` names. The default activation `com.opute.cloudflare.activate-tunneling` 1.1.0 publishes tunneling and DNS security; its pin in the manifest is re-pinned, so the 1.0.0 copy is refused. | `providers/cloudflare/dns.rs`; `evidence/e2e/journeys/inputs/cloudflare-activate-tunneling-1.1.0.yaml` |
| The site recipes on neutral names. The m20 recipe files stay as earlier gates ran them (the connector journeys pin their digest), so the moved minimal-site recipes are here; the docs recipe moved in place (1.3.0). | [`minimal-site.recipe.yaml`](minimal-site.recipe.yaml), [`minimal-site-teardown.recipe.yaml`](minimal-site-teardown.recipe.yaml), `evidence/m34/opute-io-site.recipe.yaml` |
| The site scripts activate with 1.1.0 and wait for a neutral name, since the former ones are gone. | `evidence/m35/sitelib.py` |

## Runs

Journey `m46.provider` (`make_provider_neutral.py`) runs e2e-7's public site at `e2e-c9-<run>.opute.io` on the live
account, with the dev VM rebuilt from each candidate after `make fuzz`.

- **`m46-r1`** (`rust-0.6.0-rc1`, aliases): journey defects only.
  - The alias ensure omitted the recipe's `manageHostConnector: true`, so D57 refused it as another connector.
  - The CAA records were set at the site's own name, which holds the tunnel's proxied CNAME. The agent read them back,
    but public resolvers answered no CAA there.
  - The harness refused a call to a tool missing from `tools/list`, which a hidden alias was by design.
  - Three mutating calls had no confirming read.
- **`m46-r2`** (`rust-0.6.0-rc1`, aliases): passed, then superseded by the owner's amendment. Its CAA and signing
  results were the same as r3's. r1 and r2 are retired in `.parity/retired/m46`.
- **Gate run `m46-r3`** (`rust-0.6.0-rc2`, `ded5da1d0`, no aliases): passes; `verify.py --gate e2e-neutral-tunnel`
  and `--gate e2e-dns-security` pass from the committed receipts.
  - **Catalog:** the neutral tunneling operations, the two cluster-named proxy tools and the five DNS security
    operations are listed; none of the former names is. Each of the seven former names and `create_cloudflare_tunnel`
    and `delete_cloudflare_tunnel` answers -32602 `unknown tool`; the neutral probe reports the site's tunnel routed.
  - **CAA** at `e2e-c9-m46-r3-caa.opute.io`: set (`changed: true`), read back as the agent's, seen from 1.1.1.1 and
    8.8.8.8, and a second ensure changes nothing. With the ownership file set aside, ensure and remove are refused
    naming the records and nothing changes. A zone the provider doesn't serve (`example.com`) and an extra argument
    (`type`) are refused. Removal deletes the records and the ownership file, and both resolvers stop answering.
  - **Signing** on opute.io: already `pending` at Cloudflare before m46 (the parent has no DS record), so
    `ensure-signing` changed nothing and reported the DS record and the registrar step. The turn-on path itself
    (`PATCH /dnssec`) ran only against the fake API in unit tests.
## Release and the production sites (2026-12-01/02)

- **0.6.0 published** from `rust-0.6.0-rc2` (`ded5da1d0`):
  - GitHub release v0.6.0 with the nine verified files;
  - host-agents#60 (the pin; merge `25e62b8`, tag v0.6.0, Publish run 46804451836): npm `latest` is 0.6.0;
  - MCP Registry run 46804815482: 0.6.0 is `isLatest`;
  - site promotion host-agents#61 (merge `692f79d`) from that Publish run's canary evidence.
- **Site VM on 0.6.0.** The 0.5.9 site VM is set aside in `.parity/retired/site-vm-0.5.9`. `site-restore.py --sha
  692f79d…` rebuilt it from the rc2 files and brought minimal.opute.io, www.opute.io and opute.io back in 554 s.
  They were down from 03:47:10Z to 03:56:37Z. The docs site serves the 0.6.0 catalog with its security headers, and
  the apex mail records are unchanged.
- **CAA on opute.io**, set through the site VM's agent with `ensure-caa-records` (`changed: true`): `issue`
  `letsencrypt.org`, `pki.goog` and `ssl.com`, the CAs Cloudflare's Universal SSL uses. The current certificates are
  from Google Trust Services. There is no `iodef`, since the security contact is a GitHub advisory page, not a
  reporting endpoint. 1.1.1.1 and 8.8.8.8 answer the three records, plus the `comodoca.com` and `digicert.com`
  `issue` records and the `issuewild` records Cloudflare adds at its edge for Universal SSL. Those added records are
  not in the zone's DNS records, so the agent's ownership check does not see them as foreign.

## For the owner

The DS record to add at opute.io's registrar, as the agent reports it:

```text
opute.io. IN DS 2371 13 2 2A649E33192FF0E1A3443929213AE409333AD27191565EAC128F17A95BCCFEC2
```

Once the parent publishes it, `get-signing-status` reports `active`.

## Not changed

- The `cloudflared` resource type (Q8): renaming a resource type migrates durable records; its own change.
- The K3s local-LLM names stay D19 aliases, as every built-in rename is; removing the D19/D22 aliases is its own
  change.
