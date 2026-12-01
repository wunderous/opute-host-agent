# m46: neutral provider tool names and a DNS security capability (D62)

Goal (2026-12-01): the owner accepted the plan in
[`neutral-provider-capabilities`](../../openspec/changes/archive/2026-11-30-neutral-provider-capabilities/proposal.md)
with every question answered as recommended, and asked for it to be completed. Recorded as D62.

## What changed

| Part | Code |
| --- | --- |
| A provider manifest operation may declare `aliasOf`: a hidden, deprecated alias of a listed operation of its own service with the same effect. The catalog keeps it out of `tools/list`, the published catalog and the revision, and finds it by name for calls, so admission, dispatch and audit use the called name. | `provider/definition.rs` `validate_aliases`; `catalog.rs` `Snapshot::hidden`, `build_from_descriptors`; `tools.rs` dispatch |
| The Cloudflare provider's seven former tunneling names are aliases of `opute.capability.tunneling.*`, each with its recorded schema. `create_cloudflare_tunnel` and `delete_cloudflare_tunnel`, never published, are no longer dispatched. | `providers/cloudflare/mod.rs` `TUNNEL_ALIASES` |
| `ensure_local_llm_cluster_proxy` and `remove_local_llm_cluster_proxy` are published; the K3s names are D19 aliases. The standalone catalog revision is re-pinned. | `catalog/neutral-names.json`, `builtin.rs`, `parity-manifest.json` |
| `opute.capability.dns-security.v1`: five operations (`ensure-caa-records`, `get-caa-records`, `remove-caa-records`, `ensure-signing`, `get-signing-status`), resource kind `dns-zone`, provider-neutral behind `ZoneApi`. The provider keeps the CAA set it wrote per name and refuses while a record outside it exists. | `providers/dns_security.rs`, its 11 tests |
| The Cloudflare provider implements `ZoneApi` for the zone `CLOUDFLARE_ZONE_ID` names. The opt-in activation recipe `com.opute.cloudflare.activate-dns-security` (install `mode` `activate-dns-security`) publishes tunneling and DNS security; the default activation is unchanged. | `providers/cloudflare/dns.rs`; `evidence/e2e/journeys/inputs/cloudflare-activate-dns-security.yaml` |
| The site recipes on neutral names. The m20 recipe files stay as earlier gates ran them (the connector journeys pin their digest), so the moved minimal-site recipes are here; the docs recipe moved in place (1.3.0). | [`minimal-site.recipe.yaml`](minimal-site.recipe.yaml), [`minimal-site-teardown.recipe.yaml`](minimal-site-teardown.recipe.yaml), `evidence/m34/opute-io-site.recipe.yaml` |
| The site scripts activate DNS security and wait for a neutral name, since the former ones are no longer listed. | `evidence/m35/sitelib.py` |
| The harness lets a step call a hidden alias, with its reason (`hiddenAlias`); the step is still schema-checked. | `evidence/e2e/run.py`, `evidence/e2e/e2elib.py` |

## Runs

Candidate `rust-0.6.0-rc1` (`721a8abda`), built locally after `make fuzz`; the dev VM was rebuilt from it. Journey
`m46.provider` (`make_provider_neutral.py`) runs e2e-7's public site at `e2e-c9-<run>.opute.io` on the live account.

- **`m46-r1`: journey defects only.**
  - The alias ensure omitted the recipe's `manageHostConnector: true`, so D57 refused it as another connector.
  - The CAA records were set at the site's own name, which holds the tunnel's proxied CNAME. The agent read them back,
    but public resolvers answered no CAA there.
  - The harness refused a call to a tool missing from `tools/list`, which a hidden alias is by design.
  - Three mutating calls had no confirming read.
  - Fixed in the journey and the harness; r1 is retired in `.parity/retired/m46`.
- **Gate run `m46-r2`: passes** (1327 s of steps); `verify.py --gate e2e-neutral-tunnel` and `--gate e2e-dns-security`
  pass from the committed receipts.
  - **Catalog:** the neutral tunneling operations, the two cluster-named proxy tools and the five DNS security
    operations are listed; none of the nine former names is.
  - **Aliases:** `get_cloudflare_tunnel_status` answers exactly as `probe-host-tunnel`; `ensure_cloudflared_tunnel`,
    called with the recipe's arguments, finds the tunnel in place with the same tunnel id; `create_cloudflare_tunnel`
    and `delete_cloudflare_tunnel` are `unknown tool` (-32602).
  - **CAA** at `e2e-c9-m46-r2-caa.opute.io`: set (`changed: true`), read back as the agent's, seen from 1.1.1.1 and
    8.8.8.8, and a second ensure changes nothing. With the ownership file set aside, ensure and remove are refused
    naming all three records and nothing changes. A zone the provider doesn't serve (`example.com`) and an extra
    argument (`type`) are refused. Removal deletes the records and the ownership file, and both resolvers stop
    answering within their 300 s TTL.
  - **Signing** on opute.io: already `pending` at Cloudflare before the run (signing was on; the parent has no DS
    record), so `ensure-signing` changed nothing and reported the DS record and the registrar step. The turn-on
    path itself (`PATCH /dnssec`) ran only against the fake API in unit tests.

## For the owner

The DS record to add at opute.io's registrar, as the agent reports it:

```text
opute.io. IN DS 2371 13 2 2A649E33192FF0E1A3443929213AE409333AD27191565EAC128F17A95BCCFEC2
```

Once the parent publishes it, `get-signing-status` reports `active`.

## Not changed

- The `cloudflared` resource type (Q8): renaming a resource type migrates durable records; its own change.
- The aliases stay until an OpenSpec change of their own removes them (Q4).
