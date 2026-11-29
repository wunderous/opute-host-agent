# m38: Cloudflare connectors, proven on the live account

Goal (2026-11-29): prove `cloudflare-connector-token-file` end to end against the owner's Cloudflare account. For
every placement where the Rust Cloudflare provider installs a cloudflared connector, the journey shows four things:

- the connector reads its run token from a private file;
- it carries traffic;
- nothing holds the token;
- teardown leaves nothing behind.

m37 had proven this spec by two unit tests only.

The owner authorized live tunnels and DNS records in the opute.io zone, created and deleted by the journeys only.
The journeys named only `e2e-c<n>-<run>.opute.io` hostnames and `e2e-c<n>-<run>` tunnels. The site's records,
tunnels and VM were not touched. The owner's credentials file was copied into the dev VM unread.

## Map

| # | Placement | Code | Connector reads its token from | Journey |
| --- | --- | --- | --- | --- |
| c1 | `ensure_cloudflared_tunnel`, host, user scope | `providers/cloudflare/mod.rs` `reconcile_legacy_host_tunnel` | `--token-file ~/.config/opute-cloudflare/<unit>.token`, 0600, opute | `conn.host` |
| c2 | the same, system scope | the same | never installed (K6) | `conn.host` (the refusal) |
| c3 | host, with an endpoint | `reconcile_host_tunnel` → `hostpublic::ensure_public_mcp_tunnel` | `EnvironmentFile` 0600 → `TUNNEL_TOKEN` (`public-tunnel-token-environment`; K1) | `conn.host` |
| c4 | container | `reconcile_container_tunnel` (`CONTAINER_TUNNEL_SCRIPT`) | `--token-file /etc/opute-cloudflare/tunnel-token`, 0600, root, in the container | `conn.container` |
| c5 | Kubernetes | `install_kubernetes_connector` | `--token-file` on a read-only Secret volume, `defaultMode` 0444 (K2) | `conn.kubernetes` |
| c6 | HA endpoint, two VMs | `mesh.rs` `ensure_ha_endpoint`, `install_ha_connector` | `--token-file /etc/opute-cloudflare/<unit>.token`, 0600, root, in each VM | `conn.ha` |

`connprobe.py` reads each connector's unit (or Deployment) and the file it names. It then looks for the token, raw and
base64-encoded, in four places:

- the unit or pod spec;
- every process's argv and environment, on the host and in the guest;
- both journals;
- every file of the agent's state.

It prints only paths, modes, owners, counts and yes/no answers, never the token. Each tunnel result is also checked:
its `runToken`, structured and as text, must read `[redacted]`.

## Findings

| # | Finding | Resolution |
| --- | --- | --- |
| K0 | A provider's result reached the caller and the task record with its `writeOnly` fields intact. The Cloudflare provider's run token appeared in `structuredContent.runToken` and in the text content, against `secret-placement` ("every MCP response SHALL hold no secret"). | Fixed: `dispatch_provider` delivers each provider result through `evidence::redact_result_for_delivery`, which redacts `writeOnly` fields and scrubs their values from the text content. Test `tools::tests::a_provider_results_write_only_output_never_reaches_the_caller` fails without the fix. The token exposed by draft d1 belonged to a tunnel that draft's own teardown deleted. |
| K0b | Host placement with an endpoint always failed: it requires a `localTarget` ending in `/mcp`, and Cloudflare refuses an ingress service with a path (error 1056). | Fixed: the ingress service is the target's scheme and authority (`api::ingress_service`). Test `providers::cloudflare::tests::an_ingress_service_carries_no_path`. |
| K1 | The endpoint path's connector reads its token from an `EnvironmentFile`. `cloudflare-connector-token-file` says every connector the provider installs uses `--token-file`; `public-tunnel-token-environment` (D47) says this one uses `TUNNEL_TOKEN`. | Owner question Q-M38-1. |
| K2 | The Kubernetes connector's Secret volume has `defaultMode` 0444; the spec says 0600. The volume is private to the pod and read-only; the cloudflared image runs as a non-root user, so a 0600 root-owned file would be unreadable without `runAsUser` or `fsGroup`. | Owner question Q-M38-2. |
| K3 | `remove_host_exposure` for a container connector deleted the CNAME, then failed. It never stopped the connector it had installed in the container, and Cloudflare refuses to delete a tunnel with live connections (1022). Draft d3 left its tunnel this way; it was removed by its typed teardown before anything else. | Fixed: the teardown stops and removes the container's connector unit and token file, then deletes the tunnel, waiting out 1022. Test `providers::cloudflare::tests::removing_a_container_tunnel_removes_its_connector`; journey `conn.container`. |
| K4 | No published tool removes an HA endpoint. `network-overlay.remove-ha-endpoint` is dispatched but not published, and its `endpointRef` lives only in the provider's memory. The HA tools are published only under the provider's general activation recipe (`activate.yaml`). | Owner question Q-M38-3; the journey removes the tunnel by `remove_host_exposure` (hostname and tunnel name) and deletes the VMs. |
| K5 | `remove_host_exposure` for the endpoint path removes the tunnel and its CNAME but leaves the public-MCP connector's unit, env file and binary. No published tool removes what `ensure_public_mcp_tunnel` installs. | Owner question Q-M38-3; the journey's cleanup removes them. |
| K6 | Host placement in system scope cannot install its connector. `ensure_host_artifact` has no `scope`, so the connector binary cannot be placed at `/opt/opute/cloudflared`, and the provider does not pass `scope` to `ensure_host_file`. The call failed after the tunnel and CNAME were minted, and left both. | The leftover is fixed: a connector that cannot be placed unpublishes the tunnel and CNAME the call minted, as the HA path already does (test `providers::cloudflare::tests::a_failed_connector_unpublishes_the_tunnel_it_minted`; journey `conn.host` `rolled2`). System scope itself is owner question Q-M38-4. |
| H1 | The journeys' "the CNAME is gone" check, copied from e2e-7, queried DNS over HTTPS for type CNAME. A proxied record answers only as A records at Cloudflare's edge, so that query never shows a live record: the live `www.opute.io` gives no CNAME answer either. e2e-7's committed DNS step (gate e2e-7) was therefore vacuous. Its tunnel check through the provider's status tool (`tunnelId` empty) still holds. | Fixed in these journeys: the check queries type A. Every name the drafts used was checked by A query after the run; draft d5's HA tunnel was found live and removed by its typed teardown. e2e-7's committed journey is left as recorded. |
| K7 | `opute.provider.reload` refuses an inline descriptor ("provider reload requires descriptor source"); a forced `opute.provider.install` is the same reload. The two Cloudflare activation recipes share the mode `activate`, so the general one (HA tools) is chosen only by its pinned `sha256`. | Recorded; the HA journey uses both. |

## Owner questions

- **Q-M38-1 (K1).** Should `cloudflare-connector-token-file` exclude the public-MCP connector, which D47 places in
  `TUNNEL_TOKEN`? Or should that connector move to `--token-file`?

  My recommendation: exclude it in the spec text. D47 is the later, specific decision, and the env file is 0600.
- **Q-M38-2 (K2).** Accept 0444 for a Secret volume mounted read-only into the connector's pod? Or require 0400 with
  the pod's user?

  My recommendation: require `defaultMode: 0400` and `securityContext.runAsUser` and `fsGroup` matching the
  cloudflared image's user (65532). That keeps the spec's intent. It changes a manifest, so it needs your decision.
- **Q-M38-3 (K4, K5).** Should teardown remove every connector the provider installed? That covers the HA
  connectors (by publishing `remove-ha-endpoint` with a durable reference) and the endpoint path's unit, env file
  and binary. K3's container connector is already removed, because without that the teardown failed.

  My recommendation: yes for both. Each is a new published tool or teardown, so each needs your decision.
- **Q-M38-4 (K6).** System-scope host placement needs a way to install the connector binary outside the agent
  user's home. One way is a `scope` on `ensure_host_artifact`, as `ensure_host_file` has.

  My recommendation: add `scope` to `ensure_host_artifact`, and pass `scope` on every host-file call the provider
  makes. Otherwise, refuse system scope before any tunnel is minted.

## Runs

- **Candidates:** `rust-0.5.7-rc2` (`7c9fef0d2`: K0, K0b), `rc3` (`a446a06ed`: + the K6 rollback) and `rc4`
  (`9715f06a0`: + the K3 teardown), VERSION 0.5.7. rc4's SHA256SUMS digest begins `1e242906`. The dev VM was rebuilt
  on each (`E2E_VERSION=0.5.7`). The rc1 and rc2 VMs are set aside in `.parity/m38/`.
- **Drafts:** `m38-d1` to `m38-d7`, retired in `.parity/retired/m38` (not readable by others). d1 exposed K0: its run
  token was in the task record, and its tunnel was deleted by that draft's own teardown.
  - Two drafts left a tunnel behind: d3's container tunnel (K3) and d5's HA tunnel. The d5 tunnel's reload step
    failed, and the vacuous DNS check (H1) hid it. Each was removed by `remove_host_exposure` in a one-off teardown
    run before anything else, and its status then showed no tunnel.
  - The other harness findings were mine:
    - hostnames asserted with a literal `${RUN}`;
    - a dedicated host tunnel needs `manageHostConnector: true`;
    - a token-file path check that tested the wrong file and passed vacuously;
    - undeclared user-session effects;
    - the HA tools need the general activation recipe, chosen by its sha256;
    - HA teardown must delete the VMs first.
- **Gate run `m38-r1`:** `conn.host`, `conn.container`, `conn.ha` and `conn.kubernetes` all pass, and
  `verify.py --gate e2e-connectors` passes from the committed receipts.
  - No receipt holds a run token: every `runToken` in them reads `[redacted]`.
  - After the run, no `e2e-c<n>-m38-r1.opute.io` name answers an A query, and each journey's status step reports no
    tunnel.
  - Every name the drafts used was checked the same way.
- **Coverage:** requirements with no journey (all specs) 53 → 51. `cloudflare-connector-token-file` and
  `public-tunnel-token-environment` now have journeys. `secret-placement` names the K0 test.

## Not changed

- No tool, endpoint, default or catalog entry.
- The site's records, tunnels and VM were not touched.
