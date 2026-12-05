# launcher-version Specification

## Purpose
Let a user name the npm launcher's version and the agent's in a bug report (D66).

## Requirements

### Requirement: The launcher reports its version and the agent's

When the npm launcher is run with `version`, or with `--version` as its first argument, it SHALL print
`@opute/host-agent <launcher version>` and then `host-agent <agent version>` on stdout, each on its own line, and
exit 0 (owner decision D66). The agent version SHALL be what the agent binary prints for `--version`. The binary
SHALL be resolved as `start` resolves it. The launcher SHALL NOT start the agent, and SHALL NOT require
`OPUTE_REMOTE_AGENT_ID`. It SHALL NOT read or write daemon state or a workload slice. When the agent binary cannot
be resolved or does not answer, the launcher SHALL print the launcher line, and exit 1 with an error on stderr.

#### Scenario: Both versions
- **WHEN** a user with no `OPUTE_REMOTE_AGENT_ID` runs `version` or `--version`
- **THEN** the launcher prints its own version and the agent binary's on two lines, exits 0, and the agent does not start

#### Scenario: The agent cannot answer
- **WHEN** the agent binary is missing or fails to run
- **THEN** stdout has only the launcher line, stderr says the agent version is unavailable, and the exit code is 1

### Requirement: Status names the launcher and agent versions

The JSON that `status` prints SHALL include `launcherVersion`, the launcher's version. It SHALL also include
`agentVersion`: the version the agent binary reported when this launcher started the running daemon. It SHALL be
`null` when no daemon runs or none was recorded. The other fields of `status` and its exit code SHALL be unchanged.

#### Scenario: A running daemon
- **WHEN** the launcher started the agent with `start --background` and the daemon is healthy
- **THEN** `status` names the launcher's version and the agent version the binary reported at that start

#### Scenario: No daemon
- **WHEN** no daemon runs
- **THEN** `status` names the launcher's version, `agentVersion` is `null`, and the exit code is 1 as before
