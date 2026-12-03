# neutral-instance-tool-names Specification

## Purpose
Publish instance tools and fields under provider-neutral names (D21).

## Requirements

### Requirement: Instance tools are published under neutral names
The Host Agent SHALL publish `reset_virtualization_stack`, formerly
`reset_incus_stack`, and `provision_container`'s field `hostGpuLibs`,
formerly `wslGpuLibs` (owner decision D21, extending D19). The rename SHALL
change no other name, field, output key, effect, admission class, default
or behaviour.

#### Scenario: The catalog lists the neutral name
- **WHEN** a client lists tools
- **THEN** `reset_virtualization_stack` appears, `reset_incus_stack` does not, and `provision_container` declares `hostGpuLibs` and not `wslGpuLibs`

### Requirement: The former instance name and field are refused
`tools/call` SHALL answer `reset_incus_stack` as an unknown tool, and
`provision_container` SHALL refuse `wslGpuLibs` as an argument its published
input schema does not declare (owner decision D63).

#### Scenario: A call with the former field
- **WHEN** a client calls `provision_container` with `wslGpuLibs: true`
- **THEN** the call is refused by input validation, and nothing is provisioned
