# m39: one Cloudflare connector (D57)

Goal (2026-11-28): make every cloudflared connector the Cloudflare provider installs one kind of thing: one token
rule, one durable record, one teardown. The owner accepted the design proposed after m38 ("write and start a goal
according to your proposal") as decision D57. It answers Q-M38-1 to Q-M38-4 (`evidence/m38/README.md`). The change
is `one-cloudflare-connector`.

The owner's m38 authorization still applies: live tunnels and DNS records in the opute.io zone, created and deleted
by the journeys only. The journeys named only `e2e-c<n>-<run>.opute.io` hostnames and `e2e-c<n>-<run>` tunnels.
The owner's credentials file was copied into the dev VM unread.

## The design, and what was measured before building it

| Question | D57 | Code |
| --- | --- | --- |
| Q-M38-1 (K1) | The endpoint connector reads `--token-file` from `<instance>.token`, which holds the token alone. Its next ensure restarts it and removes the Opute env file an earlier version wrote. This supersedes D47. | `hostpublic.rs` `tunnel_exec`, `ensure_public_mcp_tunnel` |
| Q-M38-2 (K2) | cloudflared runs as 65532 (`runAsUser`, `runAsGroup`, `runAsNonRoot`), with a read-only root filesystem, no privilege escalation and no capabilities. The Secret is `defaultMode` 288 (0440) with `fsGroup` 65532. | `providers/cloudflare/mod.rs` `cloudflared_manifest` |
| Q-M38-3 (K4, K5) | A durable record before minting, and one teardown driven by it. `opute.capability.public-ingress.remove` (by `endpointRef`) and the host tool `remove_public_mcp_tunnel` are published. | `providers/cloudflare/record.rs`; `mesh.rs` `remove_ha_endpoint`; `hostpublic.rs` `remove_public_mcp_tunnel` |
| Q-M38-4 (K6) | A system-scope host connector is refused before anything is minted. The endpoint path's system scope is admitted only when `get_host_info` reports `agent.serviceScope: system`. | `mod.rs` `admit` |

Two details of the proposal as first written were measured and changed before implementation. The proposal records
both:

- **0400 for host token files was dropped.** The owner of a 0600 file can chmod it, and root ignores mode bits, so
  0400 restricts no reader. `ensure_host_file`'s published range is 0600–0755. The rule is stated as who can read
  the file.
- **System scope through `ensure_host_artifact` was dropped.** That design had `ensure_host_artifact` take a `scope`
  and the connector run under `LoadCredential=`.
  - Every shipped install runs the agent as the user `opute`: the npm launcher, and the bootstrap unit
    `opute-bootstrap-mcp.service` with `User=opute`.
  - System-scope `ensure_host_file` writes only `/etc/systemd/system/*.service`.
  - So no install could place this connector's token file or binary. Q-M38-4 takes the alternative named with it:
    refuse before minting.

## Findings

| # | Finding | Resolution |
| --- | --- | --- |
| K8 | The Kubernetes connector's `localTargets` forwarders were written after the pod's `volumes:` block at list indentation, so YAML read each forwarder as a volume. It has been this way since the M9 port; no journey uses `localTargets`. | Fixed: the forwarders are containers of the pod, before `volumes:`. Test `the_kubernetes_connector_runs_unprivileged_with_a_group_readable_token`. |

## Runs

Candidate `rust-0.5.7-rc5` (`e05180d2e`, SHA256SUMS digest begins `1626688e`), VERSION 0.5.7. The dev VM was rebuilt
on it, and m38's rc4 VM is set aside in `.parity/m38/rc4-vm`.

- **Drafts `m39-d1` and `m39-d2`:** every requirement passed in both. The remaining failures were in the journeys:
  - allowances for the record directories, which the state observer never sees because it excludes
    `~/.local/state`. The journeys check the records with `connprobe2.py records` instead;
  - allowances for the endpoint path's directories in `conn2.restart`, which has no endpoint;
  - two removals with no step confirming them (`again1`, `again6`).

  Both drafts are retired in `.parity/retired/m39`. Every name they used was checked by A query afterwards: none
  answers.
- **Gate run `m39-r1`:** `conn2.host`, `conn2.restart`, `conn2.container`, `conn2.ha` and `conn2.kubernetes` all pass,
  and `verify.py --gate e2e-connectors-2` passes from the committed receipts.
  - **Token file:**
    - Every connector names `--token-file`.
    - Host files are 0600 and owned by `opute`; the connector runs as uid 1001.
    - Container and HA files are 0600 and owned by root; the connector runs as uid 0.
    - The Kubernetes file is projected as `440 0 65532`; the connector runs as uid 65532 with a read-only root
      filesystem and serves the site.
    - No unit, pod spec, argv, environment, journal, state file or record holds the token.
  - **Migration:** over a planted 0.5.6 env file and unit, `conn2.host` c3 ends with a `--token-file` unit, the env
    file removed, and no token in the connector's environment.
  - **Records:** each tunnel the journeys minted had one 0600 record in a 0700 directory, with only its reference,
    tunnel, hostnames and connector. Each was gone after its removal.
  - **Removal:**
    - By `connectorRef` alone, it removed the connector, its files, the CNAME, the tunnel and the record. That
      includes `conn2.restart`, where the agent and the provider were restarted between ensure and removal.
    - `public-ingress.remove` stopped both HA connectors while the VMs ran.
    - Repeating a removal by the same reference succeeds with nothing to do.
  - **System scope:** host placement in system scope was refused, and nothing was created (no record, tunnel, CNAME
    or unit).
  - **Leftovers:** after the run, no `e2e-c<n>-m39-r1.opute.io` name answers an A query. Every `runToken` in the
    receipts reads `[redacted]`.
- **Coverage:** requirements with no journey stay at 51 of 136. The six requirements this change added or modified
  each have an `e2e-connectors-2` journey. m38's `conn.host` reference to the removed `public-tunnel-token-environment`
  requirement is mapped in `archive-order.json`.

## Not changed

- The site's records, tunnels and VM were not touched.
- m38's journeys and `connprobe.py` stay as their gate recorded them. The new probe is `connprobe2.py`.
- `remove_public_mcp_tunnel` is the only new host tool and `opute.capability.public-ingress.remove` the only newly
  published provider operation. Both are listed in the proposal, and the tool in `catalog::ADDED`.
