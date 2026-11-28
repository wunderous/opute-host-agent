# self-probe-in-process-token Specification

## Purpose
Say how the public-MCP connector authenticates when it probes the agent's own resources: as a configured client (N4), or in process in 0.3.x (D52).

## Requirements

### Requirement: The public-MCP connector probes the agent's own resources as a configured client
When `ensure_public_mcp_tunnel` or `ensure_public_mcp_quick_tunnel` probes the origin or the public endpoint without a bearer, Host Agent SHALL mint the probe's token with `client_credentials` as the first OAuth client named in `OPUTE_OAUTH_CLIENTS`, for the probed resource (owner answer N4, `platform-neutral-host-agent`). With no client configured it SHALL send no probe request, SHALL report the endpoint with `authorizationMode` `unverified`, and SHALL NOT fail the call for that reason. The 0.3.x releases instead mint the probe token in their own store, valid for at most five minutes and revoked after the probe, and never call their token endpoint for it (owner decision D52, under D8).

#### Scenario: Probing the origin
- **WHEN** a connector tool probes its origin and `OPUTE_OAUTH_CLIENTS` names a client
- **THEN** the probe's bearer is a token issued to that client for the origin's MCP resource, and the observation reports `authorizationMode` `client-credentials`

#### Scenario: Rollback from 0.4.0
- **WHEN** 0.3.0 runs after a rollback from 0.4.0 and reconciles a connector that 0.4.0 reconciled
- **THEN** the origin probe succeeds with its in-process token, as it does before the upgrade

#### Scenario: No client configured
- **WHEN** a connector tool probes its origin and `OPUTE_OAUTH_CLIENTS` names no client
- **THEN** no probe request is sent, the observation reports `authorizationMode` `unverified`, and the call does not fail for that reason
