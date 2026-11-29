# OAuth approval tools and a provider credential

Status: **not accepted.** Moved out of `secure-oauth-issuance` in m36b (owner answer to Q-M36-1, 2026-11-28) so that
the archived spec states only what 0.5.6 ships. Building either part is a product change and needs an owner decision
first.

## Why

`secure-oauth-issuance` planned two parts that were deferred and never built:
- an MCP route for the operator's approval, so an operator using an MCP client need not open a shell on the host;
- a provider credential, so a provider that reaches the agent only through its public URL could obtain a token.

0.5.6 approves interactive authorizations only through `opute-host-agent oauth approve|deny`, and co-located providers
call back over loopback with their environment-file bearer.

## What Changes

- **Admin tools** `list_oauth_authorizations` and `approve_oauth_authorization`, callable only with the bootstrap bearer
  on a local `Host`. They add two names to the catalog.
- **Provider credential.** The provider environment gains `OPUTE_HOST_AGENT_CLIENT_ID` and
  `OPUTE_HOST_AGENT_CLIENT_SECRET_FILE`, naming `host-agent-provider` and its credential file, and providers
  authenticate with `client_secret_basic` when they verify through a public URL.

## Impact

- The published catalog gains two tools; their effect, approval and redaction need the seam's three roles (D14).
- Providers gain an OAuth secret, so the secret placement rules (D46–D51) apply to it.
- No existing behavior changes until the owner accepts this change.
