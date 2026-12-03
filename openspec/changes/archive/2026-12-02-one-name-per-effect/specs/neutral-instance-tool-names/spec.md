## REMOVED Requirements

### Requirement: The former instance name and field remain accepted
**Reason**: Decision D63 (owner, 2026-12-03): Opute has no outside users, so each effect keeps one name.
**Migration**: Call `reset_virtualization_stack`, and send `hostGpuLibs`. Replaced by "The former instance name and field are refused".

## ADDED Requirements

### Requirement: The former instance name and field are refused
`tools/call` SHALL answer `reset_incus_stack` as an unknown tool, and
`provision_container` SHALL refuse `wslGpuLibs` as an argument its published
input schema does not declare (owner decision D63).

#### Scenario: A call with the former field
- **WHEN** a client calls `provision_container` with `wslGpuLibs: true`
- **THEN** the call is refused by input validation, and nothing is provisioned
