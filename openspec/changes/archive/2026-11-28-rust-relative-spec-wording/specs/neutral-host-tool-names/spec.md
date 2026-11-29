## REMOVED Requirements

### Requirement: Go names remain hidden, deprecated aliases until cutover
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: Replaced by "Former host tool names remain hidden, deprecated aliases"; 0.5.6 still accepts them.

### Requirement: The difference is declared, exact and pinned
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: None: the map itself is the requirement.

## MODIFIED Requirements

### Requirement: Host tools are published under provider-neutral names
The Host Agent SHALL publish the eight mapped host-domain tools under their neutral names (owner decision D19). Those names SHALL be used in `tools/list`, in `get_capability_catalog`, and wherever a published descriptor names another tool. `install_virtualization_stack` SHALL take the field `packageName`, which the former `install_incus_stack` called `incusPackage`. No other name, field, output key, effect, admission class, default or behaviour SHALL change.

#### Scenario: The catalog lists neutral names only
- **WHEN** a client lists tools
- **THEN** the mapped tools appear under their neutral names, each once, and no former name from the map appears

#### Scenario: A descriptor names the neutral tool
- **WHEN** a client reads the `compact_host_vm_disk` descriptor
- **THEN** its description refers to `shutdown_host_vm_subsystem`, not `shutdown_wsl`

## ADDED Requirements

### Requirement: Former host tool names remain hidden, deprecated aliases
Each former name in the map SHALL be accepted by `tools/call` as an alias of
its neutral tool. An alias SHALL take its recorded input schema, reach the
same Consumer, and return the same result and errors. Its operation and
audit rows SHALL record the name that was called. An alias SHALL NOT appear
in `tools/list` or `get_capability_catalog`. Removing the aliases is a
contract change and needs its own OpenSpec change (owner answer to
Q-M36-2).

#### Scenario: A call by the former name
- **WHEN** a client calls `install_incus_stack` with `incusPackage`
- **THEN** the call is admitted and executed exactly as `install_virtualization_stack` with `packageName`, and its operation row names `install_incus_stack`

#### Scenario: An unknown name stays unknown
- **WHEN** a client calls a name that is neither a published tool nor a mapped alias
- **THEN** the agent answers with its unknown-tool error
