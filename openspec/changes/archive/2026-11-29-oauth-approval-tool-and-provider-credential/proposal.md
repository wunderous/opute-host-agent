# OAuth approval tools and a provider credential

Status: **withdrawn** (owner decision D59, 2026-11-29, the answer to Q-M37-2 in `evidence/m37/README.md`). Nothing
below was built, and the archive applies no spec delta. Neither part had a journey or a user:
- interactive approval works through `opute-host-agent oauth approve|deny`, and since D58 every operator decision
  reaches the agent's journal;
- co-located providers call back over loopback with their environment-file bearer.

A later need for either part starts a new change and owner decision. What follows is the proposal as it stood, kept
for the record. Its two ADDED requirements were "The operator can approve through a local admin tool" and "Providers
receive the provider credential's location" in `oauth-issuance`.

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
