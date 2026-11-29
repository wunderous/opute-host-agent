# unadmitted-callback-task-record Specification

## Purpose
Keep no durable record of a callback task that admission refused.

## Requirements

### Requirement: An unadmitted callback task keeps no durable record
The Host Agent SHALL persist no operation row or task snapshot for a delegated provider callback task before that task has been admitted (owner decision D18, extending D12). A child cancelled because the agent shut down before the provider acknowledged its handle SHALL therefore be unknown after a restart.

#### Scenario: Shutdown before acknowledgement
- **WHEN** a provider callback creates a delegated child task and the agent shuts down before the provider polls `tasks/get` for it
- **THEN** after a restart the agent answers `task not found` for the child and has no operation row for it
