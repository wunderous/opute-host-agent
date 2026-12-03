## REMOVED Requirements

### Requirement: Former host tool names remain hidden, deprecated aliases
**Reason**: Decision D63 (owner, 2026-12-03): Opute has no outside users, so each effect keeps one name.
**Migration**: Call the neutral name. Replaced by "Former host tool names are unknown tools".

## ADDED Requirements

### Requirement: Former host tool names are unknown tools
Each former name in the map, and `install_virtualization_stack`'s former
field `incusPackage`, SHALL be refused (owner decision D63). A call, a plan
node or a provider host callback naming a former tool SHALL be answered
exactly as one naming a tool that never existed. A call sending
`incusPackage` SHALL be refused by the published input schema. Error text
SHALL name the published tool.

#### Scenario: A call by the former name
- **WHEN** a client calls `install_incus_stack`
- **THEN** the call is answered with JSON-RPC error -32602 `unknown tool "install_incus_stack"`, and no operation row is written

#### Scenario: A plan node naming a former tool
- **WHEN** a client submits a plan whose node calls `shutdown_wsl`
- **THEN** the plan is refused at validation as naming an unknown tool, before any node runs
