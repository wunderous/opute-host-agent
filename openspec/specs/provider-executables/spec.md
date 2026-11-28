# provider-executables Specification

## Purpose
Build the provider executables as part of the Rust release set.

## Requirements

### Requirement: Provider executables are Rust
Each provider executable (`opute-provider-hostos`, `opute-provider-cloudflare`,
`opute-provider-tailscale` and `opute-provider-k3s`) SHALL be built from this
repository's Rust source, with the name, command line, environment and served
MCP contract (`initialize`, `tools/list`, install manifest) the v0.2.4
contract record holds, as amended by accepted decisions (D26). ollama is not
a provider (D15).

#### Scenario: A provider behaviour looks wrong
- **WHEN** a provider's recorded behaviour looks wrong
- **THEN** it is kept, the finding is recorded, and any change goes to its own proposal

### Requirement: The release set needs no Go toolchain
The release build SHALL produce the whole release set from this repository
with no Go toolchain, Go source or Go release asset. The release set ships
`opute-provider-k3s`, `opute-provider-cloudflare` and
`opute-provider-tailscale` for x64 under their recorded names.

#### Scenario: Building the release set
- **WHEN** `tools/release/build-artifacts.sh` builds the release set
- **THEN** every executable comes from `cargo`, no Go toolchain runs, and `SHA256SUMS` verifies
