## REMOVED Requirements

### Requirement: The difference is declared, isolated and pinned
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: None: the behaviour itself is stated by the requirement that remains.

## MODIFIED Requirements

### Requirement: An unadmitted callback task keeps no durable record
The Host Agent SHALL persist no operation row or task snapshot for a delegated provider callback task before that task has been admitted (owner decision D18, extending D12). A child cancelled because the agent shut down before the provider acknowledged its handle SHALL therefore be unknown after a restart.

#### Scenario: Shutdown before acknowledgement
- **WHEN** a provider callback creates a delegated child task and the agent shuts down before the provider polls `tasks/get` for it
- **THEN** after a restart the agent answers `task not found` for the child and has no operation row for it
