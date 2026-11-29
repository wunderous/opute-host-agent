## REMOVED Requirements

### Requirement: The difference stays declared and exact
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: None: the marks themselves are stated by the requirement that remains.

## MODIFIED Requirements

### Requirement: The PostgreSQL relay token is published write-only
The Host Agent SHALL publish `relayToken` with `writeOnly: true` in `release_postgresql_service_relay`, and `localRelay.relayToken` with `writeOnly: true` in `get_postgresql_service_status`, `reconcile_postgresql_service` and `remove_postgresql_service`, wherever the catalog publishes the tool (owner decision D24). No other schema keyword, tool name, effect, admission class, result or behaviour SHALL change.

#### Scenario: The catalog marks the token
- **WHEN** a client lists tools
- **THEN** each listed path carries `writeOnly: true` and keeps its recorded type and `minLength`

### Requirement: No durable sink keeps the relay token
A relay token sent to any of the four tools SHALL NOT appear verbatim in any durable row, state file, log or task response. The invocation audit, the task's argument echo, plan documents and capability bindings SHALL carry the redaction marker in its place.

#### Scenario: A canary token in each marked field
- **WHEN** a canary token is sent at each D24 path
- **THEN** every durable projection redacts it and no sink holds the canary
