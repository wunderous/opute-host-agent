## REMOVED Requirements

### Requirement: Former cluster tool names remain hidden aliases
**Reason**: Decision D63 (owner, 2026-12-03): Opute has no outside users, so each effect keeps one name.
**Migration**: Call the neutral name. Replaced by "Former cluster tool names are unknown tools".

## ADDED Requirements

### Requirement: Former cluster tool names are unknown tools
`tools/call`, plan validation and a provider's host callback SHALL answer
each former name in this map exactly as a name that never existed (owner
decision D63).

#### Scenario: A call with a former name
- **WHEN** a client calls `install_helm_chart`
- **THEN** the call is answered with JSON-RPC error -32602 `unknown tool "install_helm_chart"`
