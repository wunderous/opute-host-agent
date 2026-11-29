# cloudflare-connector-token-file Specification

## Purpose
Give every Cloudflare connector its run token through a private file, never its command line or environment.

## Requirements

### Requirement: A Cloudflare connector reads its run token from a private file
Every cloudflared connector the Rust Cloudflare provider installs, and the
connector `ensure_public_mcp_tunnel` installs, SHALL read its run token with
`--token-file` from a file that holds the token alone and that no one but
root and the identity the connector runs as can read (owner decisions D48 and
D57). No unit, pod spec, argument list, environment, record, result or log
SHALL hold the token. A host, container or HA connector's file SHALL be mode
0600 and owned by the connector's user. The Kubernetes connector's pod SHALL
run as uid and gid 65532 with `runAsNonRoot`, `readOnlyRootFilesystem`,
`allowPrivilegeEscalation: false` and every capability dropped, and its
Secret volume SHALL be mounted read-only with `defaultMode` 0440 and
`fsGroup` 65532.

#### Scenario: A host-placed and an HA connector
- **WHEN** the provider installs a host-placed connector or an HA connector in a guest
- **THEN** the unit's `ExecStart` names `--token-file` and a 0600 file owned by the connector's user holding the run token, and the unit holds no token

#### Scenario: The public-MCP connector
- **WHEN** `ensure_public_mcp_tunnel` installs its connector
- **THEN** the unit's `ExecStart` names `--token-file` and a 0600 `.token` file holding the token alone, the unit has no `EnvironmentFile`, and cloudflared's environment holds no token

#### Scenario: The Kubernetes connector
- **WHEN** the provider installs the Kubernetes connector
- **THEN** its container runs as 65532 with a read-only root filesystem, and the token file in it is mode 0440, group 65532, and named by `--token-file`

### Requirement: An env-file public-MCP connector migrates on its next ensure
When `ensure_public_mcp_tunnel` finds the connector an earlier version
installed, which reads `TUNNEL_TOKEN` from the Opute-owned env file, it SHALL
write the `.token` file and the `--token-file` unit, restart the connector,
and then remove the env file. It SHALL NOT remove an env file that lacks the
Opute marker.

#### Scenario: A 0.5.6 connector is ensured again
- **WHEN** a connector installed by 0.5.6 is ensured with the same binding
- **THEN** the unit names `--token-file`, the running connector has no `TUNNEL_TOKEN`, and the env file is gone
