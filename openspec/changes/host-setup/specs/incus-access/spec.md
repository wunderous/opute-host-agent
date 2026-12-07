## MODIFIED Requirements

### Requirement: A refused Incus socket names the remedy

When an Incus command the Host Agent runs fails because the client may not
use the daemon's socket, the agent SHALL keep the Incus client's text and
append what to do. If the agent's user is in `incus-admin` but the agent's
process isn't, the agent SHALL say that it started before the membership, and
name `npx @opute/host-agent setup`, which gives the running agent access with
no new login (D69). If the user isn't in `incus-admin`, it SHALL name
`npx @opute/host-agent setup`, which installs Incus and adds the user. Other
Incus errors are unchanged.

#### Scenario: Incus installed while the agent runs
- **WHEN** `install_virtualization_stack` has added the agent's user to `incus-admin` and an Incus command is refused the socket
- **THEN** the error says the user is in incus-admin and the agent started before that, and names `npx @opute/host-agent setup`

#### Scenario: A user without access
- **WHEN** the agent's user isn't in `incus-admin` and an Incus command is refused the socket
- **THEN** the error names `npx @opute/host-agent setup`
