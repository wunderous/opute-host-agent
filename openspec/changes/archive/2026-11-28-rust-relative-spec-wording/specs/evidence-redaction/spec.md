## REMOVED Requirements

### Requirement: Declared divergence from the pinned Go projection
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: Replaced by "Redaction changes only what is stored".

## MODIFIED Requirements

### Requirement: Two named projections, chosen by destination, not a mode flag

Host Agent SHALL expose this capability as two separately named functions
rather than one function with a parameter: a delivery projection
(`redact_for_delivery`), used only for what is returned to the caller that
requested it — synchronously, or later through a task poll, live or
restored after a restart — and a storage projection
(`redact_for_storage`), used only for what reaches durable storage (an
audit row, or a stored echo of the caller's own arguments) and never
reaches any caller. A call site SHALL use exactly one, chosen by what that
value's destination is, not by a runtime flag threaded through a shared
function.

#### Scenario: A task's own delivered result is unaffected
- **WHEN** a task-aware capability's output schema contains a field with no `properties` entry or only a bare `additionalProperties: true`, and the call completes
- **THEN** the result returned through `tasks/get`, both immediately and after a restart, carries that field's real value, unredacted

## ADDED Requirements

### Requirement: Redaction changes only what is stored
Schema-driven redaction (owner decision D13) SHALL NOT change what any
capability accepts from or returns to its caller. It SHALL change only what
is written to durable storage.

#### Scenario: Unmarked content reaches the caller
- **WHEN** a call's result carries content its output schema does not name
- **THEN** the caller receives that content unredacted, and only the durable rows carry the redaction marker
