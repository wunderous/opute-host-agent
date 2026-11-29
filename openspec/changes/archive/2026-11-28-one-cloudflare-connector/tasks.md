## 1. Decision

- [x] 1.1 Decide (owner, 2026-11-28): D57, one Cloudflare connector, answering Q-M38-1 to Q-M38-4 (`evidence/m38/README.md`). The two measured departures are recorded in the proposal.

## 2. Token rule

- [x] 2.1 `hostpublic.rs`: the public-MCP connector writes a `.token` file holding the token alone, and its unit runs `--token-file` with no `EnvironmentFile`. An Opute-owned env file from an earlier version is removed after the new unit is written and the connector restarted. Tests: `hostpublic::tests::the_tunnel_token_reaches_cloudflared_only_through_its_token_file`, `hostpublic::tests::the_public_mcp_unit_reads_a_token_file`, `hostpublic::tests::only_opute_owned_files_are_removed`. The migration from a 0.5.6 unit and env file is proven live by journey `conn2.host`.
- [x] 2.2 `providers/cloudflare/mod.rs`: the Kubernetes Deployment runs cloudflared as 65532 with a read-only root filesystem, no privilege escalation and no capabilities, and the Secret volume is mounted with `defaultMode` 288 (0440) and `fsGroup` 65532. The forwarders are containers of the pod (finding K8). Test: `providers::cloudflare::tests::the_kubernetes_connector_runs_unprivileged_with_a_group_readable_token`.

## 3. Record and teardown

- [x] 3.1 `providers/cloudflare/record.rs`: an atomic 0600 file per reference in a 0700 directory, holding no secret, with references limited to `[a-z]+-[0-9a-f]{36}`. Test: `providers::cloudflare::tests::a_connector_record_is_private_durable_and_holds_no_token`.
- [x] 3.2 `ensure_tunnel` writes the record before minting, returns `connectorRef`, and keeps the reference on a repeat. A failure of an ensure whose record and tunnel are new runs the teardown on the record.
- [x] 3.3 One teardown from a record:
  1. connectors (host unit, endpoint path through `remove_public_mcp_tunnel`, container, cluster, HA guests);
  2. CNAMEs and the tunnel, waiting out 1022;
  3. the record.

  `remove_host_exposure` takes `connectorRef`, or finds the record by tunnel name, and falls back to its arguments.
  Tests: `providers::cloudflare::tests::teardown_removes_connectors_before_the_tunnel`, `providers::cloudflare::tests::teardown_failures_keep_what_is_still_running`.
- [x] 3.4 The HA endpoint uses the store, and `opute.capability.public-ingress.remove` is published; an unknown reference succeeds with `deleted: true`. Tests: `providers::cloudflare::tests::an_unknown_ha_endpoint_reference_is_already_removed`, `providers::cloudflare::tests::every_manifest_operation_is_a_tool`.
- [x] 3.5 Host tool `remove_public_mcp_tunnel` in `catalog/source.json` and `builtin.rs`, listed in `catalog::ADDED` for the checks against Go's catalog. Tests: `hostpublic::tests::only_opute_owned_files_are_removed`, `catalog::tests::catalog_sizes_match_go`, `catalog::tests::revisions_match_manifest`.

## 4. Admission

- [x] 4.1 A system-scope host connector without an endpoint is refused before any call. With an endpoint, it is admitted only when `get_host_info` reports `agent.serviceScope: system`. Test: `providers::cloudflare::tests::a_system_scope_host_connector_is_refused_before_anything_is_minted`.

## 5. Evidence

- [x] 5.1 Release candidate `rust-0.5.7-rc5` (`e05180d2e`).
- [x] 5.2 Journeys `conn2.host`, `conn2.restart`, `conn2.container`, `conn2.ha` and `conn2.kubernetes` (`make_connectors2.py`). Gate `e2e-connectors-2` passes on m39-r1, and no `e2e-c<n>-m39-r1` name answers an A query afterwards.
- [x] 5.3 `coverage.json`, `make spec-validate`, `make e2e-test`, `make rust-check`. Archive this change.
