## 1. Decision

- [ ] 1.1 Obtain the owner's answers to Q1–Q9 (`questions.md`) and record them as a decision in the milestones register
  and `parity-manifest.json`.

## 2. Part A: implementation

- [ ] 2.1 If Q1 is A: add the hidden `aliases` list to the provider manifest model, with validation that refuses an
  alias equal to a published name or to another provider's alias, and catalog resolution that admits, dispatches and
  audits an alias as its operation without listing it. Unit tests for each rule.
  If Q1 is B: extend `catalog/neutral-names.json` and its loader to provider operations.
- [ ] 2.2 In `providers/cloudflare/mod.rs`, remove the five vendor-named operations (and the two Q2 ones, if Q2 is A)
  from `cloudflare_operations()`, and declare each as an alias of its neutral operation with its recorded input
  schema.
- [ ] 2.3 Delete the unpublished dispatch branches `create_cloudflare_tunnel` and `delete_cloudflare_tunnel` after a
  test shows `tools/call` refuses both as unknown tools today.
- [ ] 2.4 Test what `install_cloudflared_connector` and `delete_cloudflared_connector` do without `targetUri` before the
  change, and keep exactly that through the alias.
- [ ] 2.5 Q3: add the two local-LLM entries to `neutral-names.json` (or withdraw the tools).

## 3. Part B: implementation

- [ ] 3.1 Add the resource type `dns-zone` to `resource.rs` and the Service Definition
  `opute.capability.dns-security.v1` with the five operations, their schemas (`zone` bound to `dns-zone`; `issuers`
  1–8 CA domain names; `iodef` `mailto:` or `https:` only), effects and outputs.
- [ ] 3.2 Cloudflare service: zone resolution from `CLOUDFLARE_ZONE_ID` (a `zone` naming another zone is refused); CAA
  list, create and delete through `/dns_records`; DNSSEC `GET`/`PATCH /dnssec` mapped to `off`, `pending`, `active`.
- [ ] 3.3 Ownership state under `$XDG_STATE_HOME/opute/providers/com.opute.cloudflare/dns-security/`: the CAA set last
  written per name, written only after Cloudflare confirms; the refusal names the foreign records it found.
- [ ] 3.4 Unit tests against a fake API: each refusal (foreign CAA set, other zone, bad issuer, bad `iodef`, missing
  permission) changes nothing; a second `ensure` with the same input changes nothing; `remove` leaves foreign records;
  every DNSSEC status maps as specified.
- [ ] 3.5 The token never appears in an output, error, audit row or state file (schema-driven redaction check).

## 4. Catalog and seam

- [ ] 4.1 Re-pin the standalone revision and every provider catalog revision in `parity-manifest.json`.
- [ ] 4.2 `seam::seam_verifier` and `seam::recorded_tools_answer_as_recorded` pass: the new service is mounted, every
  alias reaches its operation, and no new mask is added.

## 5. Consumers

- [ ] 5.1 Move the site recipes (`evidence/m20/minimal-site.recipe.yaml`, `minimal-site-teardown.recipe.yaml`,
  `evidence/m34/opute-io-site.recipe.yaml`) to the neutral names, each with a new recipe version.
- [ ] 5.2 Move the journey generators under `evidence/e2e/journeys/` for new runs; committed runs are not edited.
- [ ] 5.3 MODIFIED deltas for `cloudflare-connector-record`, `cloudflare-tunneling` and `cloudflare-null-arguments`,
  each diffed against the current spec text first.
- [ ] 5.4 wunderous/host-agents: regenerate the site from the new catalog and update
  `docs/ddns-vs-cloudflare-tunnel.md`.

## 6. Evidence

- [ ] 6.1 Journey, gate `e2e-neutral-tunnel`: on a candidate, a site recipe using only neutral names publishes and
  removes `e2e-c*-<run>.opute.io`; the same steps by the old names behave identically; `tools/list` holds none of the
  old names.
- [ ] 6.2 Journey, gate `e2e-dns-security`, as Q7 decides: CAA set, read, refused over a foreign record, and removed at
  `e2e-c*-<run>.opute.io`, checked from 1.1.1.1 and 8.8.8.8; `get_dnssec_status` and `ensure_dnssec` on opute.io. If
  Cloudflare refuses a permission, the owner adds it and the step is rerun.
- [ ] 6.3 After the release, with the owner's word: CAA records on opute.io's apex and signing on, through the agent;
  the owner adds the DS record at the registrar; `get_dnssec_status` reports `active`.
- [ ] 6.4 Redeploy the production sites with the moved recipes (`site-deploy.py`) and check all three URLs.

## 7. Release and archive

- [ ] 7.1 Release 0.6.0 by the pin-based path, with the owner's word to publish.
- [ ] 7.2 Archive this change (`openspec archive`, `evidence/m36/archive-order.json`, `check_archive.py --write`).
