## ADDED Requirements

### Requirement: The operator can approve through a local admin tool

Host Agent SHALL publish `list_oauth_authorizations` and
`approve_oauth_authorization`. They SHALL be admitted only for the bootstrap
bearer on a request whose `Host` is local, and refused before any effect for
every other caller. Approval through them SHALL have the same effect as
`opute-host-agent oauth approve`.

#### Scenario: Local operator approves through the tool
- **WHEN** the bootstrap bearer on a local `Host` calls `approve_oauth_authorization` with a pending request's user code
- **THEN** the request is approved exactly as the CLI approves it

#### Scenario: A remote caller tries to approve
- **WHEN** any caller through a public URL calls `approve_oauth_authorization`
- **THEN** the call is refused and the pending request is unchanged

### Requirement: Providers receive the provider credential's location

Host Agent SHALL include `OPUTE_HOST_AGENT_CLIENT_ID=host-agent-provider` and
`OPUTE_HOST_AGENT_CLIENT_SECRET_FILE`, naming that client's credential file,
in the environment it gives providers, and SHALL NOT put the secret itself in
the environment. A provider that verifies through the public URL SHALL obtain
its token with `client_credentials` and that secret.

#### Scenario: Public verification with the provider credential
- **WHEN** the Cloudflare provider verifies a tunnel by authenticated `tools/list` through the public URL
- **THEN** it obtains a token as `host-agent-provider` with the secret from the named file, and `tools/list` succeeds
