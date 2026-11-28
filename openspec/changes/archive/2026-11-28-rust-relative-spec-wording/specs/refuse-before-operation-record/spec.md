## RENAMED Requirements

- FROM: `### Requirement: Refused tasks keep the Go wire contract`
- TO: `### Requirement: A refused task completes with its refusal`

## MODIFIED Requirements

### Requirement: A refused task completes with its refusal
The Host Agent SHALL answer a task-aware call refused at admission with a
task handle, and `tasks/get` SHALL report that task `completed` with the
refusal as an `isError` tool result.

#### Scenario: Refusal observed through tasks/get
- **WHEN** a client polls a task whose call was refused at admission
- **THEN** the task is `completed` and its result carries `isError` and the typed refusal code
