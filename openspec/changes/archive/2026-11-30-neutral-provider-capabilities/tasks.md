## 1. Decision

- [x] 1.1 Obtain the owner's answers to Q1–Q9 (`questions.md`) and record them as a decision in the milestones register
  and `parity-manifest.json`.

## 2. Part A: implementation

- [x] 2.1 Q1 as decided was a hidden `aliasOf` in the provider manifest model; the owner's amendment (2026-12-01, no
  outside users) drops it, so no alias mechanism is built.
- [x] 2.2 In `providers/cloudflare/mod.rs`, remove the five vendor-named operations and the two Q2 ones from
  `cloudflare_operations()` and from dispatch; a test shows each is an unknown operation.
- [x] 2.3 Delete the unpublished dispatch branches `create_cloudflare_tunnel` and `delete_cloudflare_tunnel` after a
  test shows `tools/call` refuses both as unknown tools today.
- [x] 2.4 Move the default activation recipe to 1.1.0 naming `[tunneling, dns-security]` and re-pin its sha256 in
  the manifest.
- [x] 2.5 Q3: add the two local-LLM entries to `neutral-names.json` (or withdraw the tools).

## 3. Part B: implementation

- [x] 3.1 Add the resource type `dns-zone` to `resource.rs` and the Service Definition
  `opute.capability.dns-security.v1` with the five operations, their schemas (`zone` bound to `dns-zone`; `issuers`
  1–8 CA domain names; `iodef` `mailto:` or `https:` only), effects and outputs.
- [x] 3.2 Cloudflare service: zone resolution from `CLOUDFLARE_ZONE_ID` (a `zone` naming another zone is refused); CAA
  list, create and delete through `/dns_records`; DNSSEC `GET`/`PATCH /dnssec` mapped to `off`, `pending`, `active`.
- [x] 3.3 Ownership state under `$XDG_STATE_HOME/opute/providers/com.opute.cloudflare/dns-security/`: the CAA set last
  written per name, written only after Cloudflare confirms; the refusal names the foreign records it found.
- [x] 3.4 Unit tests against a fake API: each refusal (foreign CAA set, other zone, bad issuer, bad `iodef`, missing
  permission) changes nothing; a second `ensure` with the same input changes nothing; `remove` leaves foreign records;
  every DNSSEC status maps as specified.
- [x] 3.5 The token never appears in an output, error, audit row or state file (schema-driven redaction check).

## 4. Catalog and seam

- [x] 4.1 Re-pin the standalone revision and every provider catalog revision in `parity-manifest.json`.
- [x] 4.2 `seam::seam_verifier` and `seam::recorded_tools_answer_as_recorded` pass: the new service is mounted and no
  new mask is added.

## 5. Consumers

- [x] 5.1 Move the site recipes (`evidence/m20/minimal-site.recipe.yaml`, `minimal-site-teardown.recipe.yaml`,
  `evidence/m34/opute-io-site.recipe.yaml`) to the neutral names, each with a new recipe version.
- [x] 5.2 Move the journey generators under `evidence/e2e/journeys/` for new runs; committed runs are not edited.
- [x] 5.3 MODIFIED deltas for `cloudflare-connector-record`, `cloudflare-tunneling` and `cloudflare-null-arguments`,
  each diffed against the current spec text first.

## 6. Evidence

- [x] 6.1 Journey `m46.provider` (one live run, both gates): gate `e2e-neutral-tunnel` (the catalog lists no former
  name, each former name and the unpublished dispatch names are unknown tools) and gate `e2e-dns-security`
  (CAA set, read, refused over a foreign record and removed at `e2e-c9-<run>-caa.opute.io`, checked from 1.1.1.1 and
  8.8.8.8; signing on opute.io). Passed on `m46-r3` (`evidence/m46/README.md`).

## 7. Archive

- [x] 7.1 Archive this change (`openspec archive`, `evidence/m36/archive-order.json`, `check_archive.py --write`).

The host-agents site regenerated from the new catalog with `docs/ddns-vs-cloudflare-tunnel.md` on the neutral names,
the release (0.6.0, with the owner's word, given 2026-12-01 as "Complete the goal"), the site VM's move to it, the
production sites on the moved recipes, and CAA records on opute.io follow this change's merge; `evidence/m46` records
them.
