# m40: operator decisions in the agent's journal (D58), and a withdrawal (D59)

Goal (2026-11-29): answer the two m37 owner questions (`evidence/m37/README.md`). The owner took both
recommendations:

- **Q-M37-1 → D58:** the agent logs the operator's OAuth decisions. Change
  [`operator-audit-in-journal`](../../openspec/changes/archive/2026-11-29-operator-audit-in-journal/proposal.md),
  archived; it modifies `oauth-issuance` "Issuance is audited without secrets".
- **Q-M37-2 → D59:** `oauth-approval-tool-and-provider-credential` is withdrawn. It was archived
  ([proposal](../../openspec/changes/archive/2026-11-29-oauth-approval-tool-and-provider-credential/proposal.md))
  with no spec delta, and no tool, environment variable or credential changes.

## The design

| Part | Code |
| --- | --- |
| `oauth approve`, `deny`, `revoke-consent`, `revoke-client` and `rotate-secret` still print their line to stderr. Each also records the line's event and fields as one row of `operator_audit` in `authz.sqlite`, in the decision's transaction. A refused command records nothing. | `oauth.rs` `decide`, `revoke_consent`, `revoke_client`, `rotate_secret`, `record_operator_line` |
| The agent logs each row as an `oauth` line with `source=operator` and `recorded_at`, then deletes it. It does this when the store opens and before each request. A line is never lost, and it can repeat only if the agent stops between writing it and deleting it. | `oauth.rs` `log_operator_lines`; `store.rs` `AuthzStore::open`; `transport.rs` `route` |
| The agent's own provisioning (`provision`, or `rotate-secret` for a lost secret) is not recorded: the agent logs it itself. | `oauth.rs` `provision`, `replace_secret` |
| The table is created with `CREATE TABLE IF NOT EXISTS`, both by the agent and by the command, so a store an earlier agent prepared takes a line. No other table or column changes, so 0.5.7 rolls back over it and ignores the table. | `oauth.rs` `OPERATOR_AUDIT_DDL` |

Each test fails without the part it proves, and two were checked by removing that part:
- `store::tests::a_store_without_the_outbox_is_served` fails without the drain at start;
- `operator_decisions_reach_the_agents_log` (`tests/oauth_issuance.rs`, the real binary) fails without the drain
  before each request.

## Runs

Candidate `rust-0.5.8-rc1` (`f8a4ab999`, VERSION 0.5.8), built after `make fuzz` (three targets, 20 s each, no
finding). The journey starts its own agent from the candidate's release binary, so the dev VM image was not rebuilt.

- **Draft `m40-d1`:** every product check passed. Two journey mistakes failed it:
  - `contains` compares whole lines, and `recorded_at` differs per run. `authprobe2.py` now checks that it is
    numeric and leaves it out of the lines.
  - `revoke-client ops` revoked one token, the one the rotate probe minted with the new secret, not zero.
- **Draft `m40-d2`:** passes. Both drafts are retired in `.parity/retired/m40`.
- **Gate run `m40-r1`:** `auth2.operator` passes, and `verify.py --gate e2e-auth-2` passes from the committed
  receipts.
  - **While the agent ran:** each decision was recorded and gone from the store after the agent's next request.
    The rows ran approve, deny, consent approve, revoke-consent, deny, rotate-secret and revoke-client. A request
    with only `revoke-client ci` recorded showed one row, and the agent's next request left none.
  - **While the agent was stopped:** `revoke-client ops` was recorded. The restarted agent logged it and emptied the
    store.
  - **The journal:** each operator line appears once with `source=operator` and a numeric `recorded_at`. The counts
    are `{approve: 2, deny: 2, revoke-consent: 1, rotate-secret: 1, revoke-client: 2}`, and no CLI decision is
    unmarked. The refused late approval logged nothing. None of the secrets, tokens, codes or verifiers the journey
    handled is in the journal.

## Not changed

- No tool, endpoint, auth path, default, environment variable or catalog entry.
- m37's `make_auth.py`, `authprobe.py` and journeys stay as gate e2e-auth recorded them.
- The site VM, shared Incus, tunnels and Cloudflare were not touched.
