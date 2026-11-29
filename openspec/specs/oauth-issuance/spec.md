# oauth-issuance Specification

## Purpose
Issue OAuth tokens only against a client secret or an operator's approval, bound to a resource this agent serves (D8).

## Requirements

### Requirement: Every issued token is backed by a credential or an operator approval

Host Agent SHALL issue an OAuth access token only when the request proves a
confidential client's registered secret (`client_credentials`) or redeems a
code from an authorization request the host operator approved
(`authorization_code`). No issuing path SHALL accept a request whose only
proof is network location, the `Host` header, the `Origin` header, or
possession of a client identifier.

#### Scenario: client_credentials without a secret
- **WHEN** a caller posts `grant_type=client_credentials` for any client and omits the client secret or sends a wrong one
- **THEN** the token endpoint answers 401 `invalid_client` and no token row is written

#### Scenario: Confidential client with no registered secret
- **WHEN** a client is registered as confidential but has no stored secret hash and a caller requests `client_credentials` for it with any secret
- **THEN** the token endpoint answers 401 `invalid_client`

#### Scenario: Public client cannot use client_credentials
- **WHEN** a caller requests `client_credentials` for `host-agent-bootstrap` or a CIMD client
- **THEN** the token endpoint answers 400 `unauthorized_client` and no token row is written

#### Scenario: Unapproved authorization request
- **WHEN** a client starts `/oauth/authorize` and the operator has not approved the request and no remembered consent applies
- **THEN** no authorization code is issued and the client never receives a redirect carrying a code

### Requirement: Provisioned credentials for machine clients

Host Agent SHALL hold a secret for the built-in confidential client
`host-agent-provider` and for each machine client the operator lists in
`OPUTE_OAUTH_CLIENTS` (`platform-neutral-host-agent`). Secrets SHALL be at
least 256 bits of randomness. The store SHALL keep only their hashes. The
plaintext SHALL be delivered only through files under `<state>/credentials/`
with mode 0600 in a 0700 directory owned by the agent user. A machine client
no longer listed SHALL lose its tokens, its store row and its credential
file at the next start. Secrets SHALL NOT appear on any command line, in any
MCP result, or in any log line.

#### Scenario: First start provisions credentials
- **WHEN** Host Agent starts with an empty state directory and `OPUTE_OAUTH_CLIENTS=ci`
- **THEN** `credentials/host-agent-provider.json` and `credentials/ci.json` exist with mode 0600, and `authz.sqlite` holds only their hashes

#### Scenario: A client is no longer listed
- **WHEN** Host Agent restarts without `ci` in `OPUTE_OAUTH_CLIENTS`
- **THEN** `ci`'s tokens are revoked, its row is deleted and `credentials/ci.json` is gone

#### Scenario: Rotation revokes outstanding tokens
- **WHEN** the operator runs `opute-host-agent oauth rotate-secret` for a provisioned client
- **THEN** a new secret file is written atomically, the old secret stops working, and every token issued to that client is revoked

### Requirement: Provider access paths

Co-located provider processes SHALL reach Host Agent over the loopback
endpoint with the bearer from the environment file their install recipe gives
them; this path SHALL need no token grant. Host Agent SHALL NOT hand a
provider an OAuth client secret. A token request through the public URL
without client authentication SHALL be refused like any other
unauthenticated request.

#### Scenario: Co-located callback
- **WHEN** a Cloudflare or Tailscale provider installed by its recipe calls back to the agent through the loopback endpoint with its environment-file bearer
- **THEN** the call is authorized without any token grant

#### Scenario: Provider without the credential
- **WHEN** a provider requests a token through the public URL without client authentication
- **THEN** the token endpoint answers 401 `invalid_client` and no token is written

### Requirement: Self-probes authenticate as a configured client

When Host Agent probes one of its own MCP resources, it SHALL authenticate as
`self-probe-in-process-token` states: with `client_credentials` as a
configured machine client, or report the endpoint `unverified` when none is
configured (owner answer N4). A probe of an endpoint that is not one of its
own resources SHALL require a caller-supplied bearer.

#### Scenario: Probing a foreign endpoint without a bearer
- **WHEN** the MCP exposure probe targets an endpoint that is not one of this agent's resources and no bearer is supplied
- **THEN** the probe fails without minting any token

### Requirement: Operator approval of interactive authorization requests

`/oauth/authorize` SHALL validate the client, the exact redirect URI, PKCE
`S256` and the resource. It SHALL then record a pending authorization request
with a random identifier, a short user code and an expiry of at most ten
minutes, and show an approval page. Approval or denial SHALL be possible only
through `opute-host-agent oauth approve|deny`, run by a user who can read
the agent's state directory. No route on the HTTP listener and no MCP tool
SHALL approve a request. The
approval page SHALL contain no approval control and SHALL forbid framing and
caching.

#### Scenario: Operator approves from the CLI
- **WHEN** a CIMD client starts authorization and the operator runs `opute-host-agent oauth approve <user code>` before expiry
- **THEN** the waiting page redirects to the registered redirect URI with a single-use code, `iss` and `state`, and the code redeems with the matching PKCE verifier for the requested resource

#### Scenario: Operator denies
- **WHEN** the operator runs `opute-host-agent oauth deny <user code>`
- **THEN** the client is redirected with `error=access_denied` and no code exists for that request

#### Scenario: Request expires
- **WHEN** ten minutes pass without a decision
- **THEN** the request is marked expired, the page reports expiry, and a later approval of that user code fails

#### Scenario: Approval is not reachable over HTTP
- **WHEN** any HTTP request to the listener, authenticated or not, attempts to change a pending request's status
- **THEN** the request has no effect on the pending authorization

#### Scenario: Remembered consent
- **WHEN** the operator approved a client for a resource with consent remembered and the same client authorizes the same resource before the consent expires
- **THEN** the code is issued without a pending step, and revoking the consent makes the next authorization pending again and revokes that client's tokens for the resource

### Requirement: Issued tokens name only resources this agent serves

The `resource` bound to an issued token SHALL be the canonical MCP URI of the
issuing request: its scheme (`https` when `X-Forwarded-Proto` says so), its
`Host` and `/mcp`. A client reaching the agent through a tunnel therefore
obtains a token for the public endpoint from the public token endpoint. Any
other resource SHALL be refused with `invalid_target`.

#### Scenario: Minting for an arbitrary host
- **WHEN** an authenticated client requests a token for `https://unrelated.example/mcp`
- **THEN** the token endpoint answers 400 `invalid_target` and writes no token row

#### Scenario: Minting through a tunnel
- **WHEN** a configured client posts to `https://<public host>/oauth/token` through a tunnel that forwards `X-Forwarded-Proto: https`, for resource `https://<public host>/mcp`
- **THEN** the token is issued with that resource

### Requirement: Redirect, client metadata and abuse hardening

Redirect URIs SHALL match a registered value exactly. The one exception is
loopback redirects, which SHALL match on scheme, host and path with any port.
Client ID metadata documents SHALL be fetched over HTTPS without redirects,
from the address vetted at resolution time, and SHALL be refused for
loopback, private, link-local, unspecified, multicast and metadata addresses.
Repeated failed grants SHALL be rate limited per client and per remote
address. The limit SHALL apply only to failing requests: a request that
proves a valid secret or redeems a valid code SHALL be served even while its
client or address is limited, because callers behind a tunnel share the
loopback address. Pending authorization requests SHALL be capped in total and
per client.

#### Scenario: Redirect prefix trick
- **WHEN** a registered client's request uses `http://127.0.0.1.attacker.example/cb`
- **THEN** authorization is refused as an invalid redirect

#### Scenario: CIMD DNS rebinding
- **WHEN** a client metadata host resolves to a public address at check time and to a private address afterwards
- **THEN** the fetch connects only to the vetted public address

#### Scenario: Failures from a shared address do not lock out a valid client
- **WHEN** repeated failed grants from the loopback address put it under backoff and a configured client then requests a token with its valid secret from the same address
- **THEN** the token is issued, while a further failing request answers 429 `slow_down`

#### Scenario: Pending request flood
- **WHEN** a client already has the maximum number of pending requests
- **THEN** further authorization requests answer `temporarily_unavailable` without creating rows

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

### Requirement: Migration revokes pre-existing tokens

On the first start of a build that implements this capability, Host Agent
SHALL revoke every token row written before the migration, make
`host-agent-bootstrap` a public client, provision any missing built-in
secrets, and record the migration. The migration SHALL be idempotent, SHALL
delete no data, and SHALL only add tables and columns, leaving every
pre-existing one with its meaning.

#### Scenario: Upgrade with live tokens
- **WHEN** a host with unexpired tokens starts this build for the first time
- **THEN** those tokens are rejected with 401, and bootstrap-bearer access keeps working

#### Scenario: Idempotent migration
- **WHEN** the build restarts after the migration
- **THEN** no further tokens are revoked and no credential is regenerated
