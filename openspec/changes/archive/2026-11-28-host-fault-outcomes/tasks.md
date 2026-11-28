## 1. Decision

- [x] 1.1 Owner decision on the outcomes of each host fault the spec does not state. Decided 2026-11-10 as D31: the outcomes in the proposal.
- [x] 1.2 Add D31 to the migration's owner decision table.

## 2. Evidence

- [x] 2.1 Journeys for each fault in `make_e2e6.py`, run on the release candidate.
  Settled (m36): done. `make_e2e6.py` holds the nine e2e-6 journeys; they ran on rust-0.5.0-rc1 in run `m28-r1`.
- [x] 2.2 Gate `e2e-6` verifies from the committed receipts.
  Settled (m36): done. Gate `e2e-6` verifies run `m28-r1`, 9 journeys, from the committed receipts (`make cutover-readiness`).
