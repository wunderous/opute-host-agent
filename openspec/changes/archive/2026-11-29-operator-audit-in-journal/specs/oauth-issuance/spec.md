## MODIFIED Requirements

### Requirement: Issuance is audited without secrets

Host Agent SHALL log one structured line per token issuance, denial,
approval, consent change, rotation and revocation. Each line SHALL carry the
client identifier, grant, resource, outcome and remote address, and SHALL NOT
contain a secret, token, authorization code or PKCE verifier.

An operator command that approves, denies, revokes a consent, revokes a
client's tokens or rotates a secret SHALL print its line and SHALL also record
it in the authorization store, in the same transaction as the decision. The
agent SHALL log each recorded line in its own log, marked `source=operator`
with the time it was recorded, when it opens the store and before it handles
each request, and SHALL then remove it from the store. A recorded line SHALL
NOT be lost, and SHALL NOT be logged again once removed. A command that
refuses records nothing.

#### Scenario: Audit line content
- **WHEN** configured client `ci` obtains a token
- **THEN** one log line records `client_id=ci`, the grant, the resource and success, and a scan of the log finds neither the secret nor the token

#### Scenario: Operator decision reaches the agent's log
- **WHEN** the operator runs `opute-host-agent oauth approve` for a pending request while the agent runs
- **THEN** the agent's own log has one `event=approve` line with `source=operator` and `decided_by=cli` before the agent answers its next request, and the store keeps no recorded line

#### Scenario: Decision while the agent is stopped
- **WHEN** the operator runs `opute-host-agent oauth revoke-client ops` while the agent is stopped, and the agent then starts
- **THEN** the agent's log has one `event=revoke-client` line for `ops` with `source=operator`, logged at start
