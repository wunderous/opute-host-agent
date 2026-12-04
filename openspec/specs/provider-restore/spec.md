# provider-restore Specification

## Purpose
Restore every active provider generation, including one whose provider starts after the agent (D64).

## Requirements

### Requirement: Active provider generations are restored when their provider answers
The Host Agent SHALL reconnect each durable active provider generation as it
starts, before its listener accepts. A generation whose provider is not
answering yet, because the connection or the install-manifest call fails,
SHALL be retried in the background, with waits doubling from 1 s to 30 s,
until it is restored, until it is no longer its provider's active generation,
or until the agent stops (owner decision D64). A restore that fails at any
other stage SHALL be logged and not retried. A late restore and an activation
SHALL NOT run at the same time, and a late restore SHALL NOT mount a
generation that is no longer active. The agent SHALL serve its other tools
while a restore is pending.

#### Scenario: The agent starts before its providers
- **WHEN** the agent starts with durable active generations whose providers are not answering
- **THEN** it serves, logs each restore as pending, and lists none of those providers' tools

#### Scenario: The providers start later
- **WHEN** those providers start while the agent runs
- **THEN** without another agent restart each generation is restored and its tools are listed, and work the providers did before the restart, such as a tunnel, is still reported as it was

#### Scenario: The agent stops while a restore is pending
- **WHEN** the agent stops before a provider answers
- **THEN** the retry ends, and an attempt already in progress finishes before the providers are disposed
