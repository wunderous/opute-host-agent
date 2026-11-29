# m37: the auth contract, proven

Goal (2026-11-29): prove the auth contract 0.5.6 ships end to end, fix what the proof finds, and settle the OAuth parts
that were never built. m36 had left the auth specs proven by unit tests only (finding A6).

## Before and after

| | Before (`24aabf1a0`) | After |
| --- | --- | --- |
| `oauth-issuance` requirements with a journey | 1 of 9 | 8 of 9 (the ninth, a probe of a foreign endpoint, has named tests) |
| Auth specs with no journey and no named test | `self-probe-in-process-token`, `write-only-relay-token` (2), `cloudflare-connector-token-file` | none |
| Requirements with no journey (all specs) | 63 | 53 |
| Requirements with no journey and no named test (all specs) | 31 | 27 |
| Gate `e2e-auth` | none | passes on `m37-r1`: three journeys, 21 requirement checks |

## Map

For each requirement: what the code does, and where it is proven. "Journey" means a step of gate `e2e-auth` on the
dev VM, against the release candidate. "Test" means a Rust test run by `make rust-check`.

### oauth-issuance

| Requirement / scenario | Code | Proven by |
| --- | --- | --- |
| Every token is backed by a credential or an approval: no secret, wrong secret, public client, unapproved request | `oauth::client_credentials`, `transport::token_endpoint`, `oauth::poll` | journey `auth.issuance` (`noSecret`, `wrongSecret`, `public`, `authzHttp`); `oauth::tests::client_credentials_require_a_registered_secret` |
| Confidential client with no stored hash | `oauth::client_credentials` | test `oauth::tests::a_confidential_client_with_an_empty_hash_cannot_authenticate`. A journey would have to edit the store by hand. |
| Provisioned credentials: first start, unlisted client, rotation | `oauth::prepare`, `provision`, `deprovision`, `rotate_secret`; `cli::run_oauth` | journey `auth.issuance` (`files`, `gone`, `rotate`) |
| Provider access paths: co-located callback, provider without the credential | `provider::delegation`, `token_endpoint` | journey `auth.issuance` (`providerPublic`); e2e3a's k3s provider calls back over loopback (gate e2e-3a) |
| Self-probes authenticate as a configured client; a foreign endpoint needs a bearer | `mcpprobe::probe_authenticated`, `oauth::probe_credential` | journey `auth.secrets` (no client: unverified; with a client: the origin probe's token is issued to it) |
| Operator approval: approve, deny, expiry, not reachable over HTTP, remembered consent | `transport::authorize_endpoint`, `authorize_status`; `oauth::decide`, `revoke_consent`; `cli::run_oauth` | journey `auth.issuance` (`authzApprove`, `authzDeny`, `authzHttp`, `authzConsent`); expiry by test `oauth::tests::a_request_past_its_expiry_cannot_be_approved` (a journey would wait ten minutes) |
| Tokens name only resources this agent serves: an arbitrary host, minting through a tunnel | `transport::canonical_mcp_resource`, `authorize` | journey `auth.issuance` (`unrelated`, `tunnel`, `tunnelUse`, `tunnelLoopback`); test `oauth_issuance::a_token_minted_through_a_tunnel_names_the_public_endpoint` |
| Hardening: redirect prefix, CIMD rebinding, shared-address backoff, pending flood | `oauth::redirect_allowed`, `fetch_client_metadata`, `Backoff`, `begin_authorization` | journey `auth.issuance` (`authzPrefix`, `backoff`, `authzFlood`); tests `oauth::tests::the_metadata_fetch_connects_only_to_the_vetted_address`, `oauth_issuance::failures_from_a_shared_address_do_not_lock_out_a_valid_client` |
| Issuance is audited without secrets | `oauth::audit` and its callers | journey `auth.issuance` (`audit`: every value the journey handled searched in the journal); test `oauth_issuance::issuance_and_revocation_are_audited_without_secrets` |
| Migration revokes pre-existing tokens: upgrade with live tokens, idempotent | `oauth::prepare` | journey `auth.migration` (a Go v0.2.4 store with a live token, started twice) |

### Other auth specs

| Spec | Proven by |
| --- | --- |
| `self-probe-in-process-token` | journey `auth.secrets`; test `mcpprobe::tests::without_a_machine_client_a_probe_reports_unverified_and_sends_nothing`. The 0.3.x rollback scenario is D52's and was proven on 0.3.0 (m25). |
| `write-only-relay-token` | journey `auth.secrets` (a canary at each D24 path; the catalog's marks); test `catalog::tests::d24_marks_the_relay_token_write_only` |
| `cloudflare-connector-token-file` | tests `providers::cloudflare::tests::a_host_connector_never_carries_its_run_token_on_argv` and `an_ha_connector_keeps_its_run_token_in_a_private_file`. A journey needs the Cloudflare API, which is a shared runtime. `ensure_public_mcp_tunnel`'s connector reads its token from an `EnvironmentFile`; that is `public-tunnel-token-environment`, proven by e2e6.secret-sweep. |

Tests that existed but that no task named are listed in `evidence/m36/archive-order.json` `namedTests`. The archive
check requires each one to exist.

## Findings

| # | Finding | Resolution |
| --- | --- | --- |
| G1 | `/oauth/revoke` (RFC 7009) revoked a token without a log line. `oauth-issuance` requires one line per revocation. | Fixed: the endpoint logs `event=revoke` with the token's client, resource, outcome (`revoked` or `unknown`) and remote address. Test `oauth_issuance::issuance_and_revocation_are_audited_without_secrets` fails without the fix. |
| G2 | `oauth rotate-secret ops` refuses a provisioned client unless the operator's environment, or `--env-file`, carries `OPUTE_OAUTH_CLIENTS`. | Not a defect: the CLI reads the agent's configuration the way the agent does, which is also how it finds the state directory, and the refusal names the setting. |
| G3 | `oauth approve`, `deny`, `revoke-consent`, `revoke-client` and `rotate-secret` log their audit line to the operator's own stderr. On a service install, that line is not in the agent's journal. | Owner question Q-M37-1. |
| G4 | Through a forged `Host`, a configured client can mint a token naming any host. That token is accepted only on requests carrying the same `Host` and `X-Forwarded-Proto`, on this agent. | Recorded. The spec binds the audience to the request's canonical URI, and nothing leaves the agent, so this is not a defect. |
| G5 | The `oauth help` text pointed at `openspec/changes/secure-oauth-issuance`, which m36 archived. | Fixed: it names `openspec/specs/oauth-issuance`. |

## Owner questions

- **Q-M37-1, operator decisions in the journal (G3).** `oauth-issuance` requires one line per approval, consent change,
  rotation and revocation, and does not say where the line goes. The agent's own events are in its journal. The
  operator's decisions are printed to the operator's terminal and kept nowhere.

  My recommendation: when the agent next reads a decided request (the poll that hands out the code or the denial),
  it logs the decision. For `rotate-secret`, `revoke-client` and `revoke-consent`, a row in the store would be read
  and logged at the agent's next request. That is a new durable record, so it needs your decision.
- **Q-M37-2, `oauth-approval-tool-and-provider-credential` (task 1.1).** No journey or user needs either part:
  - interactive approval works through the CLI;
  - co-located providers call back over loopback with their environment-file bearer.

  My recommendation: withdraw both parts, unless you have a user in mind for either.

## Runs

- **Candidate `rust-0.5.7-rc1`:** built from `269179dbb` (0.5.6, plus G1 and G5), VERSION 0.5.7, SHA256SUMS
  `d993e134…`. The dev VM was rebuilt on it (`E2E_VERSION=0.5.7`). The 0.5.6 VM is set aside in
  `.parity/m37/devvm-0.5.6-rc1`.
- **Drafts:** `m37-d1` to `m37-d3`, retired in `.parity/retired/m37`.
  - Every requirement passed on the first draft.
  - The harness findings were mine: a transient unit not declared as an effect, an unused allowance, a cleanup
    command that began with `;`, and the `release` step's outcome, which was unknown until the first run.
- **Gate run `m37-r1`:** `auth.issuance`, `auth.migration` and `auth.secrets` all pass, and
  `verify.py --gate e2e-auth` passes from the committed receipts. Each journey restores the snapshot in its preflight.
  - The issuance journey waits 62 s twice, so that failed grants from the loopback address fall outside the backoff
    window.
  - The migration journey starts the published Go v0.2.4 release on its own store, as the migration source. It
    is not compared with Rust.

## Not changed

- No tool, endpoint, auth path, default or catalog entry.
- `oauth-approval-tool-and-provider-credential` stays active and not accepted until Q-M37-2 is answered.
- The site VM, shared Incus, tunnels and Cloudflare were not touched.
