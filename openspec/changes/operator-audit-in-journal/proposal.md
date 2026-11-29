# Operator decisions in the agent's journal

Status: **accepted** (owner decision D58, 2026-11-29, the answer to Q-M37-1 in `evidence/m37/README.md`, as
recommended).

## Why

`oauth-issuance` requires one audit line per approval, consent change, rotation and revocation. m37 (finding G3) found
that the five operator commands, `oauth approve`, `deny`, `revoke-consent`, `revoke-client` and `rotate-secret`, print
their line only to the operator's stderr. On a service install the agent's journal is the record, and none of these
decisions reach it.

## What Changes

- Each of the five commands still prints its line to stderr. In the same transaction as the decision, it also records
  the line's event and fields as one row of a new table, `operator_audit`, in `authz.sqlite`.
- The agent logs each recorded row as its own `oauth` line, with the row's fields plus `source=operator` and
  `recorded_at` (the Unix time the command recorded it). It then deletes the row. It does this when it opens the store
  and before it handles each request.
- A row is deleted only after its line is written, so a line is never lost. If the agent stops between the two, the
  line can repeat once.
- A decision the command refuses records nothing.
- The row holds only the fields of the stderr line, which never carry a secret, token, authorization code or PKCE
  verifier.

## Impact

- **Durable state:** one table, created with `CREATE TABLE IF NOT EXISTS` by the agent and by the command; no other
  table or column changes (`Migration revokes pre-existing tokens` allows only added tables and columns).
  - A rollback to 0.5.7 ignores the table. Rows recorded after the rollback are not written, and rows left from before
    it are logged by the next 0.5.8 start.
- **Wire, catalog, tools, environment:** unchanged.
- **Spec:** "Issuance is audited without secrets" gains the rule and two scenarios.
