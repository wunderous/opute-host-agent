## MODIFIED Requirements

### Requirement: OCI selector values follow the neutral value map
The Host Agent SHALL publish the selector values formerly named `podman`, `buildah` and `buildkit` as `container-engine`, `image-builder` and `build-daemon` (owner decision D23, extending D19). The map applies to the `builder` field of `ensure_oci_builder` and `build_and_push_oci_image`, to the `runtime` field of `configure_oci_storage`, `inspect_container_storage` and `cleanup_container_storage`, and to the `runtime` field of `reconcile_serving_assignment` (owner decision D63). `auto`, `process` and `kubernetes` SHALL stay as they are. No tool name, field name, output key, effect, admission class, default or behaviour SHALL change.

#### Scenario: The catalog lists the neutral values
- **WHEN** a client lists tools
- **THEN** each mapped field's enum lists the published values, and no former value appears

#### Scenario: Results publish the neutral value
- **WHEN** a mapped tool returns a structured result with a `builder` or `runtime` key whose value is a former value
- **THEN** that key carries the published value, at any depth, and every other value is returned unchanged

## REMOVED Requirements

### Requirement: Former OCI selector values remain accepted
**Reason**: Decision D63 (owner, 2026-12-03): Opute has no outside users, so each effect keeps one name.
**Migration**: Send the published value. Replaced by "Former OCI selector values are refused".

## ADDED Requirements

### Requirement: Former OCI selector values are refused
A call or plan node that sends a former value in a mapped field SHALL be
refused by the published input schema's enum (owner decision D63). Host
state the domain persists SHALL keep the former values, and a Consumer SHALL
keep reading them, so a host's stored OCI state is unchanged.

#### Scenario: A call with a former value
- **WHEN** a client calls `ensure_oci_builder` with `builder: podman`
- **THEN** the call is refused by input validation, and no builder is installed
