# One Cloudflare connector

Status: **accepted (owner, 2026-11-28) as D57**. It answers Q-M38-1 to Q-M38-4 (`evidence/m38/README.md`).

## Why

m38 ran every cloudflared placement the Cloudflare provider installs against the live account (gate `e2e-connectors`,
run m38-r1). Each placement worked, but each had been built separately. Each had its own token delivery, its own
teardown, and either its own rollback or none. The four open questions came from that:

- **K1:** the endpoint path's connector read its token from an `EnvironmentFile` into `TUNNEL_TOKEN` (D47). Every
  other connector uses `--token-file` (D48). An environment variable is inherited by every child process and can be
  read from `/proc/<pid>/environ` by the same user.
- **K2:** the Kubernetes connector's Secret volume had mode 0444.
- **K4 and K5:**
  - The HA endpoint's reference lived only in the provider's memory, and no published tool removed the endpoint.
  - No tool removed what the endpoint path installs: its unit, token file and binary.
- **K6:** a system-scope host connector could not be installed. The call failed only after the tunnel and CNAME had
  been minted.

## What changes

1. **One token rule.**
   - Every connector reads its run token with `--token-file`. The file is readable by no one but root and the
     identity the connector runs as.
   - No unit, argument list, environment, record, result or log holds the token.
   - The endpoint path's connector moves to `--token-file`. Its token file holds the token alone.
   - Its next `ensure_public_mcp_tunnel` rewrites an older connector's unit, restarts the connector, and removes the
     old env file. This supersedes D47 and retires `public-tunnel-token-environment`.
2. **Kubernetes.**
   - The pod runs as uid and gid 65532, the cloudflared image's user (`runAsUser`, `runAsGroup`, `fsGroup`), with
     `runAsNonRoot`, `readOnlyRootFilesystem`, `allowPrivilegeEscalation: false` and every capability dropped.
   - The Secret volume's `defaultMode` is 0440, so the token is readable by root and the pod's own group only.
3. **A durable connector record.**
   - Before its first Cloudflare call, the provider writes a record of what the call will create. It names the
     placement, target, tunnel name, hostnames, units and files, and holds no secret.
   - The record is a 0600 file in a 0700 directory under the provider's state directory
     (`$XDG_STATE_HOME/opute/providers/com.opute.cloudflare/connectors`).
   - The ensure result returns the record's reference (`connectorRef`, or `endpointRef` for an HA endpoint).
   - A repeat ensure of the same tunnel keeps the reference.
4. **One teardown**, driven by the record:
   1. stop and remove every connector;
   2. wait until Cloudflare lets the tunnel go (error 1022 for up to 90 s);
   3. delete the CNAMEs and the tunnel;
   4. delete the record.
   - A failed ensure runs the same teardown on its own record.
   - `remove_host_exposure` uses the record named by `connectorRef`, or the record of the same tunnel. A connector
     with no record, installed by an older version, is removed as before.
   - The HA endpoint's removal is published as `opute.capability.public-ingress.remove`, taking `endpointRef`. An
     unknown reference succeeds with `deleted: true` and touches nothing, as the Tailscale provider's removal does.
   - A new host tool, `remove_public_mcp_tunnel`, removes what `ensure_public_mcp_tunnel` installed: its unit, token
     file, old env file and binary. It mirrors `remove_public_mcp_quick_tunnel`, and the provider calls it on teardown.
5. **Admission before minting.**
   - The provider checks placement, scope and target before its first Cloudflare call, so a refusal creates nothing.
   - No shipped install runs the agent as root. In system scope the agent writes only systemd unit files, so it
     could never place this connector's token file or binary. A system-scope host connector with no endpoint is
     therefore refused.
   - The endpoint path's system scope, which needs a root agent, is admitted only when `get_host_info` reports
     `agent.serviceScope: system`.

## Departures from the proposal as first written

The owner accepted the design as first proposed. Before implementing it, two of its details were measured, and both
were changed:

- **Mode 0400 instead of 0600 for host files.** This adds no protection: the owner of a 0600 file can chmod it, and
  root ignores mode bits. It would also widen `ensure_host_file`'s published mode range (0600–0755). The rule is
  therefore stated as who can read the file. Host, container and HA files already meet it at 0600.
- **A `scope` on `ensure_host_artifact`, and `LoadCredential=` for system scope.** No shipped install runs the agent
  as root, and system-scope `ensure_host_file` writes only unit files. Making system scope work would widen two
  published host tools for an install that doesn't exist. Q-M38-4 therefore takes the alternative named with it:
  refuse before minting.

## Impact

- **Tools:**
  - one new host tool, `remove_public_mcp_tunnel`;
  - one newly published provider operation, `opute.capability.public-ingress.remove`;
  - a new output field, `connectorRef`, and input field, `connectorRef`, on the tunnel operations;
  - the catalog revision changes.
- **Units and manifests:** the endpoint path's unit and the Kubernetes Deployment change. Existing endpoint
  connectors migrate on their next ensure.
- **Rollback to 0.5.6:**
  - The new unit keeps the Opute marker and the env file is gone, so 0.5.6's `ensure_public_mcp_tunnel` writes its
    env-file unit and env file again.
  - The `.token` file stays until removed by hand.
  - 0.5.6 ignores records; its teardown works from tunnel names, as before.
- **Spec:**
  - `cloudflare-connector-token-file` is modified;
  - `public-tunnel-token-environment` is removed;
  - `cloudflare-connector-record` and `public-mcp-tunnel-removal` are added.
