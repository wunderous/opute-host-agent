# public-mcp-tunnel-removal Specification

## Purpose
Remove what ensure_public_mcp_tunnel installed: its connector, unit, token file and binary.

## Requirements

### Requirement: The public-MCP connector can be removed
The Host Agent SHALL publish the destructive host tool
`remove_public_mcp_tunnel`, which takes `bindingId`, `scope` and `confirm`
(owner decision D57). Without `confirm: true` it SHALL refuse before any
effect. It SHALL stop and disable the connector `ensure_public_mcp_tunnel`
installed for that binding and scope, then remove its unit, its `.token`
file, any env file an earlier version wrote, and its binary. It SHALL remove
a file only at the Opute-owned path for the binding: the unit and env file
only when they carry the Opute marker, and the binary only when its digest
is the pinned connector's. It SHALL report every attempt, and a failed one
SHALL make the result `ready: false` with status `cleanup_failed`.

#### Scenario: Removing a connector
- **WHEN** `remove_public_mcp_tunnel` is called with `confirm: true` for a binding `ensure_public_mcp_tunnel` set up
- **THEN** the service is inactive, and its unit, token file and binary are gone

#### Scenario: Nothing to remove
- **WHEN** it is called for a binding with no connector
- **THEN** the result is `ready: true`, and each attempt reports `removed: false`
