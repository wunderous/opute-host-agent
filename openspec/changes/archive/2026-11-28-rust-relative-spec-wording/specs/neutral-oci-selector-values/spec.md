## REMOVED Requirements

### Requirement: Go values remain accepted until cutover
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: Replaced by "Former OCI selector values remain accepted"; 0.5.6 still accepts them.

### Requirement: The difference stays declared and exact
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: None: the map itself is the requirement.

## MODIFIED Requirements

### Requirement: OCI selector values follow the neutral value map
The Host Agent SHALL publish the selector values formerly named `podman`, `buildah` and `buildkit` as `container-engine`, `image-builder` and `build-daemon` (owner decision D23, extending D19). The map applies to the `builder` field of `ensure_oci_builder` and `build_and_push_oci_image`, and to the `runtime` field of `configure_oci_storage`, `inspect_container_storage` and `cleanup_container_storage`. `auto` SHALL stay `auto`. No tool name, field name, output key, effect, admission class, default or behaviour SHALL change.

#### Scenario: The catalog lists the neutral values
- **WHEN** a client lists tools
- **THEN** each mapped field's enum lists the published values, and no former value appears

#### Scenario: Results publish the neutral value
- **WHEN** a mapped tool returns a structured result with a `builder` or `runtime` key whose value is a former value
- **THEN** that key carries the published value, at any depth, and every other value is returned unchanged

## ADDED Requirements

### Requirement: Former OCI selector values remain accepted
A call or plan node that sends a former value SHALL be validated as the
published value and SHALL reach the same Consumer with the same behaviour.
Host state the domain persists SHALL keep the former values. Retiring them is
a contract change and needs its own OpenSpec change (owner answer to
Q-M36-2).

#### Scenario: A call with a former value
- **WHEN** a client calls `ensure_oci_builder` with `builder: podman`
- **THEN** it behaves exactly as the same call with `builder: container-engine`
