## 1. Decision

- [x] 1.1 Decide (owner, 2026-11-29): D58, the agent logs operator decisions, answering Q-M37-1 (`evidence/m37/README.md`).

## 2. Outbox

- [x] 2.1 `oauth.rs`: `operator_audit` table; the five operator commands record their line in the decision's transaction, and a refused command records nothing. Tests: `oauth::tests::each_operator_decision_records_its_line_once`, `oauth::tests::a_refused_decision_records_nothing`.
- [x] 2.2 The agent logs each recorded line with `source=operator` and `recorded_at`, then deletes it, when the store opens and before each request. `rotate_secret` keeps the agent's own provisioning line out of the table. Tests: `oauth::tests::recorded_lines_are_logged_then_removed`, `store::tests::a_store_without_the_outbox_is_served` (fails without the drain at start), and `operator_decisions_reach_the_agents_log` in `tests/oauth_issuance.rs` (the real binary; fails without the drain before each request).

## 3. Evidence

- [x] 3.1 Release candidate `rust-0.5.8-rc1` (`f8a4ab999`), after `make fuzz`.
- [x] 3.2 Journey `auth2.operator` (`make_auth2.py`, probe `authprobe2.py`). Gate `e2e-auth-2` passes on m40-r1.
- [x] 3.3 `coverage.json`, `make spec-validate`, `make e2e-test`, `make rust-check`, `make rust-suites`. Archive this change.
