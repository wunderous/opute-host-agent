## REMOVED Requirements

### Requirement: Instance tools follow the neutral name map
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: Replaced by "Instance tools are published under neutral names".

### Requirement: Go names and fields remain accepted until cutover
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: Replaced by "The former instance name and field remain accepted"; 0.5.6 still accepts them.

### Requirement: The difference stays declared and exact
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: None: the map itself is the requirement.

## ADDED Requirements

### Requirement: Instance tools are published under neutral names
The Host Agent SHALL publish `reset_virtualization_stack`, formerly
`reset_incus_stack`, and `provision_container`'s field `hostGpuLibs`,
formerly `wslGpuLibs` (owner decision D21, extending D19). The rename SHALL
change no other name, field, output key, effect, admission class, default
or behaviour.

#### Scenario: The catalog lists the neutral name
- **WHEN** a client lists tools
- **THEN** `reset_virtualization_stack` appears, `reset_incus_stack` does not, and `provision_container` declares `hostGpuLibs` and not `wslGpuLibs`

### Requirement: The former instance name and field remain accepted
`tools/call` SHALL accept `reset_incus_stack` as a hidden alias with its
recorded input schema, reaching the same Consumer and recording the called
name. `provision_container` SHALL accept `wslGpuLibs` with the meaning of
`hostGpuLibs`. Neither SHALL appear in a published catalog. Removing the aliases is a contract change and needs its own OpenSpec change (owner answer to Q-M36-2).

#### Scenario: A call with the former field
- **WHEN** a client calls `provision_container` with `wslGpuLibs: true`
- **THEN** it behaves exactly as the same call with `hostGpuLibs: true`
