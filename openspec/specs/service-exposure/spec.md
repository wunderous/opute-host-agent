# service-exposure Specification

## Purpose
Make the published service-domain call usable in every serving configuration.

## Requirements

### Requirement: A published service domain call can succeed
The Host Agent SHALL resolve the target of `configure_service_domain` and
`remove_service_domain` from the inputs their published schema declares.

#### Scenario: Standalone mode maps a hostname
- **WHEN** a client of the one serving profile, which was standalone mode before 0.4.0, calls `configure_service_domain` with every input its listed schema requires
- **THEN** the Ingress is created for the named service, or the call fails with a typed error about those inputs
