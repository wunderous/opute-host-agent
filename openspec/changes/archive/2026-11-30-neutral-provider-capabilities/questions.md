# Owner questions

Each has a recommendation; the decision is recorded as the next free D-number in the milestones register.

## Part A

### Q1. Where do a provider's aliases live?

- **A (recommended):** an optional, hidden `aliases` list on an operation in the provider manifest model. One
  mechanism for built-in and external providers (D14), and a third-party provider can rename its operations the same
  way. It extends `opute-provider-plugin.v1`, so manifest validation gains collision rules.
- **B:** extend `catalog/neutral-names.json` to provider operations. Smaller, but only this repository's providers
  could use it.

### Q2. `probe_host_exposure` and `remove_host_exposure`

Their names are neutral, but each duplicates a neutral operation of `opute.capability.tunneling.v1`.

- **A (recommended):** make them hidden aliases too, so each tunneling effect has one published name.
- **B:** keep them published, as "host exposure" names a non-tunnel provider could also implement.

### Q3. The two local-LLM K3s proxy tools

- **A (recommended):** rename them to `ensure_local_llm_cluster_proxy` and `remove_local_llm_cluster_proxy`, old names
  as hidden aliases (D22's pattern).
- **B:** withdraw them; their descriptions already say to prefer `runtime-recipe.v1`. A larger contract change.

### Q4. When can the aliases go?

- **A (recommended):** not in this change. As Q-M36-2 answered for D19 and D22, removal needs its own OpenSpec change,
  once Opute Platform confirms it no longer calls them.
- **B:** state a removal release now and warn in the alias's audit row until then.

## Part B

### Q5. The five DNS security operations

- **A (recommended):** as in the proposal: `ensure_dns_caa_records`, `get_dns_caa_records`, `remove_dns_caa_records`,
  `ensure_dnssec`, `get_dnssec_status`, in `opute.capability.dns-security.v1`.
- **B:** CAA only now, DNSSEC later.

### Q6. Turning DNSSEC off

- **A (recommended):** no operation. Turning signing off while the registrar holds a DS record breaks resolution, so it
  stays a console step.
- **B:** a `remove_dnssec` that refuses while the parent zone still publishes a DS record for it.

### Q7. Live checks on opute.io

The journey can't test DNSSEC elsewhere: the only zone the agent's credentials serve is opute.io.

- **A (recommended):** the journey sets and removes CAA records only at `e2e-c*-<run>.opute.io` names (a CAA set at a
  name governs only that name and below, so production certificates are unaffected), and calls `ensure_dnssec` on
  opute.io itself. That leaves the zone signed and `pending` until you add the DS record at the registrar, which
  changes nothing for resolvers until then and is the outcome you want anyway.
- **B:** test DNSSEC only against a fake API, and turn it on for opute.io by hand.

### Q8. The `cloudflared` resource type

- **A (recommended):** leave it in this change and record it as a gap; renaming a resource type migrates durable
  records and needs its own change.
- **B:** rename it here, with a migration.

### Q9. The form of the DNS operation names

The proposal uses short names (`ensure_dns_caa_records`). Part A makes the provider's dotted operation IDs the only
published tunneling names, as the K3s and Tailscale providers already do.

- **A (recommended):** the same here: `opute.capability.dns-security.ensure-caa-records`, `.get-caa-records`,
  `.remove-caa-records`, `.ensure-signing`, `.get-signing-status`. One naming form for every provider operation.
- **B:** publish the short names, as the built-in catalog does.
