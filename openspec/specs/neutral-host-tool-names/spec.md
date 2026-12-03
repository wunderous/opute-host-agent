# neutral-host-tool-names Specification

## Purpose
Publish host tools under provider-neutral names (D19).

## Requirements

### Requirement: Host tools are published under provider-neutral names
The Host Agent SHALL publish the eight mapped host-domain tools under their neutral names (owner decision D19). Those names SHALL be used in `tools/list`, in `get_capability_catalog`, and wherever a published descriptor names another tool. `install_virtualization_stack` SHALL take the field `packageName`, which the former `install_incus_stack` called `incusPackage`. No other name, field, output key, effect, admission class, default or behaviour SHALL change.

#### Scenario: The catalog lists neutral names only
- **WHEN** a client lists tools
- **THEN** the mapped tools appear under their neutral names, each once, and no former name from the map appears

#### Scenario: A descriptor names the neutral tool
- **WHEN** a client reads the `compact_host_vm_disk` descriptor
- **THEN** its description refers to `shutdown_host_vm_subsystem`, not `shutdown_wsl`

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
