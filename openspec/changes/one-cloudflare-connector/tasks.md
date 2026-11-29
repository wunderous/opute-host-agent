## 1. Decision

- [x] 1.1 Decide (owner, 2026-11-28): D57, one Cloudflare connector, answering Q-M38-1 to Q-M38-4 (`evidence/m38/README.md`). The two measured departures are recorded in the proposal.

## 2. Token rule

- [ ] 2.1 `hostpublic.rs`: the public-MCP connector writes a `.token` file holding the token alone, and its unit runs `--token-file` with no `EnvironmentFile`. An Opute-owned env file from an earlier version is removed after the new unit is written and the connector restarted. Tests: the unit and the token file's content, and the migration from a 0.5.6 unit and env file.
- [ ] 2.2 `providers/cloudflare/mod.rs`: the Kubernetes Deployment runs as 65532 with a read-only root filesystem, no privilege escalation and no capabilities, and the Secret volume is mounted with `defaultMode` 0440 and `fsGroup` 65532. Test of the rendered manifest.

## 3. Record and teardown

- [ ] 3.1 The provider's record store: an atomic 0600 file per reference in a 0700 directory, holding no secret, with references limited to `[a-z]+-[0-9a-f]{36}`. Tests: no token in a record, an unsafe reference refused, and a round trip through a fresh store, as after a restart.
- [ ] 3.2 `ensure_tunnel` writes the record before minting, returns `connectorRef`, and keeps the reference on a repeat. A failure runs the teardown on the record.
- [ ] 3.3 One teardown from a record:
  1. connectors (host unit, endpoint path through `remove_public_mcp_tunnel`, container, HA guests);
  2. CNAMEs and the tunnel, waiting out 1022;
  3. the record.

  `remove_host_exposure` takes `connectorRef`, or finds the record by tunnel name, and falls back to its arguments.
  Tests for each placement's steps and their order.
- [ ] 3.4 The HA endpoint uses the store. `opute.capability.public-ingress.remove` is published; an unknown reference succeeds with `deleted: true`.
- [ ] 3.5 Host tool `remove_public_mcp_tunnel` in `catalog/source.json` and `builtin.rs`. Tests: confirm required, Opute marker and digest checks, attempts reported.

## 4. Admission

- [ ] 4.1 A system-scope host connector without an endpoint is refused before any call. With an endpoint, it is admitted only when `get_host_info` reports `agent.serviceScope: system`. Test: nothing is minted on refusal.

## 5. Evidence

- [ ] 5.1 Release candidate `rust-0.5.7-rc5`.
- [ ] 5.2 Journeys `conn.host`, `conn.container`, `conn.ha`, `conn.kubernetes` and `conn.restart` updated to the token rule, the record and the published removals. Gate `e2e-connectors-2` passes on m39-r1, and no `e2e-c<n>-m39-r1` name answers an A query afterwards.
- [ ] 5.3 `coverage.json`, `make spec-validate`, `make e2e-test`, `make rust-check`. Archive this change.
