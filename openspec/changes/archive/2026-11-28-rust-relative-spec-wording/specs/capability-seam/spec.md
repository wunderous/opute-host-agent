## REMOVED Requirements

### Requirement: The seam changes no observable contract
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: Replaced by "Moving onto the seam changes no observable contract", which is checked by the Rust tests and journeys instead of reruns against Go.

## MODIFIED Requirements

### Requirement: Every capability has three verified roles
Every capability the Rust Host Agent implements SHALL have a Service
Definition, a Service Provider and at least one Consumer. The Service
Definition SHALL use the provider manifest model and SHALL come from the one
descriptor source or, for an external provider, its validated manifest. The
Service Provider SHALL be mounted in the one service context. The Consumer
SHALL be public catalog dispatch, a plan or recipe node, or another service
that declares the capability as a dependency. A seam verifier SHALL report
every capability's roles and SHALL fail when an implemented capability is
reached outside the service context and is not listed as a seam gap.

#### Scenario: Built-in host tool
- **WHEN** the seam verifier inspects a published built-in tool such as `get_host_info`
- **THEN** it reports the tool's Service Definition, the built-in provider's mounted service that offers it, and public dispatch as a Consumer

#### Scenario: Definition without a provider
- **WHEN** the descriptor source defines a capability that no mounted service offers
- **THEN** the capability stays published exactly where the recorded catalog publishes it, every call fails closed with the typed `not_implemented` capability error, and the seam verifier reports it as unported, never as compliant

#### Scenario: Provider without a definition
- **WHEN** a built-in or external provider offers an operation that has no Service Definition
- **THEN** the mount is refused, what was already mounted is disposed, and the catalog and its revision are unchanged

#### Scenario: Dispatch outside the service context
- **WHEN** an implementation is selected by tool name instead of through the service context
- **THEN** the seam verifier fails

### Requirement: Built-in and external capabilities follow one architecture
Built-in and external capabilities SHALL share the Service Definition model,
registration in the one service context, dependency and family rules,
resolution, the invocation interface and the admission pipeline. They SHALL
differ only in distribution, trust, and the per-capability contracts the
v0.2.4 contract record holds. Distribution: the built-in provider is
compiled in, is mounted by the composition root before the listener accepts
requests, has no install, recipe, durable generation record or provider
status entry, and is disposed by the composition root after accepted work
drains. Trust: it runs in process and carries no delegation token. Each
such contract SHALL be declared in the design with its owner.

#### Scenario: A built-in mount fails
- **WHEN** the built-in provider fails to mount during startup
- **THEN** the services already mounted are disposed in reverse order and the agent exposes no usable MCP listener

#### Scenario: Shutdown with work in flight
- **WHEN** the agent shuts down while an accepted plan still dispatches built-in tools
- **THEN** provider generations are disposed when serving stops, the built-in services stay available until accepted work drains, and then they are disposed exactly once in reverse mount order

### Requirement: Provider families cannot reach built-in families
Built-in capability families and the built-in provider identity SHALL use
identifiers that a provider manifest cannot express. The family, dependency
and displacement rules SHALL be the same for every service, so no provider
can depend on, publish into or displace a built-in family. A provider
manifest that names a built-in family SHALL be refused when it is validated.

#### Scenario: A provider depends on a capability family
- **WHEN** a provider generation declares a dependency on a capability family that only built-in services implement
- **THEN** its manifest is refused as declaring an invalid dependency, and the catalog and its revision are unchanged

#### Scenario: A provider publishes into a family
- **WHEN** a provider generation publishes operations in a capability family
- **THEN** no built-in tool is displaced, and only that provider's own operations change in the catalog

## ADDED Requirements

### Requirement: Moving onto the seam changes no observable contract
Mounting a capability on the seam SHALL NOT change any published name,
descriptor, effect, approval, idempotency, resource binding, error, catalog
revision, admission order, task behaviour, durable record or default. The
Rust tests and the journeys that cover the capability SHALL pass after the
move with no new mask.

#### Scenario: The catalog after a move
- **WHEN** a capability moves onto a mounted service
- **THEN** `seam::seam_verifier` and `seam::recorded_tools_answer_as_recorded` pass, and the catalog revision is unchanged

#### Scenario: A test fails after a move
- **WHEN** a covering test or journey fails after a capability moves onto the seam
- **THEN** the move is not accepted, and the failure is not masked
