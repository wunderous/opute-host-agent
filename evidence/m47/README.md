# m47: one name per effect (D63)

The owner said "Write and start and complete that goal" on 2026-12-03, which accepted the
[`one-name-per-effect`](../../openspec/changes/archive/2026-12-02-one-name-per-effect/proposal.md) plan as D63, with
Q1–Q4 as recommended. Released as 0.7.0.

## What changed

- **Former names.** The 20 former D19/D21/D22 tool names are unknown tools (-32602) in calls, plans and provider
  callbacks.
- **Former fields and values.** `incusPackage` and `wslGpuLibs` are refused as arguments the tool does not take.
  `podman`, `buildah` and `buildkit` are outside the published enums.
- **The name map.** `catalog/neutral-names.json` stays as the rename table the published catalog is built from. It
  no longer creates aliases.
- **Serving runtime.** `reconcile_serving_assignment`'s `runtime` publishes `container-engine`. Its Consumer still reads
  `podman`.
- **Resource type.** `cloudflared` is no longer a resource type. A URI naming it is refused with `resource_binding`,
  `unknown resource type`.
- **Text and internal callers.** Error text names published tools. The Cloudflare Kubernetes connector calls
  `put_cluster_secret` and `delete_cluster_resource`.
- **Catalog revision.** The standalone catalog revision is re-pinned to `sha256:04ab3f59…`: only the serving runtime
  enum changed.

## Evidence

- **Unit tests.** `catalog::tests::neutral_names_replace_go_names`, `d21_former_name_and_field_are_refused`,
  `callbacks_name_published_host_tools` and `d23_publishes_neutral_selector_values`;
  `seam::former_names_fields_and_values_are_refused`; `plan_mcp::tests::plans_refuse_former_names_and_fields`; and
  `resource::tests::cloudflared_is_not_a_resource_type`.
- **Repo checks.** `make fuzz`, `rust-check`, `rust-suites`, `e2e-test` and `spec-validate` pass.
- **Gate `e2e-one-name`, run `m47-r5`.** The candidate is `rust-0.7.0-rc2`, built from `befa735bd`. The journey
  `m47.one-name` ran in 6 minutes:
  - The dev VM was built from the published 0.6.0 release set (`rust-0.6.0-rc2`). e2e-7's public site came up at
    `e2e-c10-m47-r5.opute.io` on 0.6.0, and its tunnel probed `routed: true`.
  - The host was then upgraded in place. The agent and both providers stopped, the candidate's binaries replaced
    theirs, and the providers started before the agent (see run r2 below). On the same state, the agent reports
    `0.7.0` and the 0.6.0 tunnel still probes `routed: true`.
  - `tools/list` (189 tools) holds no former name and no former value, and the serving runtime lists
    `["process", "container-engine", "kubernetes"]`.
  - Each of the 20 former names answers -32602 `unknown tool`.
  - `wslGpuLibs`, `incusPackage` and `podman` are refused by input validation, and no container is created.
  - A `cloudflared` URI is refused.
  - The rest of e2e-7 runs on the candidate: the recipe runs again, a pod is deleted and comes back, the page serves,
    and the teardown recipe removes the CNAME, the tunnel and the guest.

### Runs retired under `.parity/retired/m47`

None of r1–r4 found a product defect.

- **r1.** The upgrade step wrote the provider binaries to e2e-7's default release path (v0.5.0) and stopped with the
  agent down. Its tunnel and DNS record were left in the account, and I deleted them through the Cloudflare API from
  inside the VM.
- **r2.** The upgrade started the agent before the providers. The agent reconnects active provider generations only
  as it starts, so it logged "provider generation restore skipped" (connection refused) and published none of their
  tools. Every release behaves this way. Its leftovers were deleted the same way.
- **r3.** Every product assertion passed. The journey's version pattern and its undeclared upgrade effects failed the
  run.
- **r4.** Passed on `rust-0.7.0-rc1` (`53c127410`). CI's supply-chain check then found `pin-project-lite` 0.2.17
  yanked upstream, so `befa735bd` moves it to 0.2.19 and rc2 is built from that commit. r5 reran the gate on rc2,
  since a release is built from the commit it tags.

## Follow-up seen in passing

An agent restarted while its providers are down does not reconnect them later. On a host where the units start in
the other order, provider tools stay unpublished until the agent restarts again.

## Release and the production sites (2026-12-03)

- **GitHub release v0.7.0.** The nine verified files of `rust-0.7.0-rc2`, targeting `befa735bd`. A fresh download
  checks against `SHA256SUMS`.
- **wunderous/host-agents#62.** Merged as `ac4160ce`: `release/v0.7.0.json`, the launcher at 0.7.0, the 0.7.0 catalog
  as a preview, and docs naming `list_compute_clusters` and `get_cluster_resource`. Tag `v0.7.0` is on that commit.
  Publish run 47052943414 put npm `latest` at 0.7.0, and its read-only canary passed all seven checks.
- **MCP Registry.** Run 47053282865 lists 0.7.0 as latest.
- **wunderous/host-agents#63.** Merged as `caf73ef5`: the site is promoted to the verified 0.7.0 catalog. "Publish
  site image" run 47053534084 succeeded.
- **Site VM.** Rebuilt on 0.7.0 with `site-restore.py --sha caf73ef5…`. The sites were down from 06:54:36Z to
  07:00:37Z, 348 s in all. The 0.6.0 VM is kept in `.parity/retired/site-vm-0.6.0`.
  - www.opute.io, opute.io and minimal.opute.io answer 200, and the docs serve the 0.7.0 catalog.
  - The opute.io CAA records (letsencrypt.org, pki.goog, ssl.com) and the apex mail records are unchanged.
