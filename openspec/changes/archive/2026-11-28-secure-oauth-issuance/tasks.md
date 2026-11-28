## 1. Harness: declared divergences and contract suites

- [x] 1.1 `compare.divergences`: ids defined in `tools/parity/divergences.json`
  (decision, reason, path, drop rule). Applied to Go-vs-Rust only. The
  verifier checks that each cited decision is approved in
  `parity-manifest.json`, that every declaration was applied, and that none
  is stale.
- [x] 1.2 Contract suites (`tools/parity/contracts/*.json`) run against one
  implementation, with `expect` assertions on status, headers, JSON fields,
  CLI exit, store rows, file modes and logs, and `capture` for chained
  values. `parity contract` writes a hashed evidence bundle.
- [x] 1.3 Rust canaries (`tools/parity/rust-canaries.json`): patched Rust
  builds must turn the named contract scenario red.

## 2. Rust: credentialed client_credentials

- [x] 2.1 `client_credentials` requires a stored secret hash and a matching
  secret (`client_secret_basic` or `client_secret_post`). Public clients get
  `unauthorized_client`.
- [x] 2.2 Provisioned `opute-mcp-host` (when no operator secret) and
  `host-agent-provider` secrets in `<state>/credentials/*.json` (0600 in
  0700, atomic write), hashes only in the store. `oauth rotate-secret`
  revokes the client's tokens.
- [x] 2.3 Audience restriction (`invalid_target`): the request's canonical
  URI or an active public binding endpoint. Bindings arrive with M8; until
  then only the canonical URI.
- [x] 2.4 Migration `oauth-issuance.v1`: revoke pre-existing tokens, make
  `host-agent-bootstrap` public, record the migration. Idempotent.
- [x] 2.5 Failed-grant backoff, and audit lines (with a scan test for
  secrets and tokens).

## 3. Rust: operator-approved authorization_code

- [x] 3.1 The `pending_authorizations` and `consents` tables, user codes and
  limits.
- [x] 3.2 `/oauth/authorize`: validation (client, exact redirect with the
  RFC 8252 loopback rule, PKCE S256, resource), the pending request, and the
  approval page (no approve control; `no-store`, `DENY`,
  `frame-ancestors 'none'`, `no-referrer`). `/oauth/authorize/status`
  answers with a redirect (approved) or `access_denied`.
- [x] 3.3 `/oauth/token` with `grant_type=authorization_code`: single-use
  code, client, redirect and PKCE checks, resource bound to the request.
- [x] 3.4 CLI `opute-host-agent oauth pending|approve|deny|consents|revoke-client|rotate-secret`.
- [x] 3.5 Remembered consent (default 30 days, `0` disables), with revocation.
- [x] 3.6 Client ID metadata documents fetched over HTTPS from the vetted
  address, with no redirects, size and time limits, and SSRF rules.

## 4. Later milestones

Settled in m36 (owner accepted Q-M36-1, 2026-11-28): the spec states what
0.5.6 does, and the two parts never built moved to
`oauth-approval-tool-and-provider-credential`, which is not accepted.

- [x] 4.1 Moved, not built: the `list_oauth_authorizations` /
  `approve_oauth_authorization` admin tools. 0.5.6 approves only through the
  `oauth` CLI, which the spec now states.
- [x] 4.2 Moved, not built: `OPUTE_HOST_AGENT_CLIENT_ID` and
  `OPUTE_HOST_AGENT_CLIENT_SECRET_FILE` in the provider environment.
  Providers call back over loopback with their bearer; no code reads either
  variable.
- [x] 4.3 Superseded. Self-probes authenticate as a configured client (N4,
  `self-probe-follows-n4`), and a token's audience is the issuing request's
  canonical URI, which is the public endpoint for a request through a tunnel
  (`transport::token_endpoint`).

## 5. Evidence

- [x] 5.1 An `oauth-issuance` contract suite covering every flow and negative
  case in the spec that exists before M8, with Rust canaries caught. The
  public-binding audience and self-probe scenarios join the suite with 4.3.
- [x] 5.2 The M2 corpus stays Go-vs-Rust clean outside declared D8 paths,
  and the store cross-read still passes.
- [x] 5.3 The go-sdk real client completes an approved authorization against
  Rust. Receipt: `evidence/local-e2e/native-2026-10-12-r8/oauth-sdk-client/receipt.json`
  (go-sdk v1.7.0 approve, plus a deny negative control).
- [x] 5.4 Rust tests for the restated spec: `oauth::tests::client_credentials_require_a_registered_secret`,
  `oauth::tests::a_confidential_client_with_an_empty_hash_cannot_authenticate`,
  `oauth::tests::credential_files_are_private_and_hold_the_only_plaintext`,
  `oauth::tests::configured_machine_clients_are_provisioned_and_dropped_when_unlisted`,
  `oauth::tests::migration_revokes_once_and_is_idempotent`,
  `oauth::tests::approval_flow_issues_one_code_bound_to_the_request`,
  `oauth::tests::approved_code_redeems_with_pkce_and_consent_skips_the_wait`,
  `oauth::tests::denial_and_limits`, `oauth::tests::redirect_rules`,
  `oauth::tests::metadata_and_ssrf_rules`, `oauth::tests::backoff_after_repeated_failures`,
  `oauth::tests::approval_page_has_no_control_and_escapes`, and the
  `oauth-issuance` contract suite (`make parity-contracts`).
