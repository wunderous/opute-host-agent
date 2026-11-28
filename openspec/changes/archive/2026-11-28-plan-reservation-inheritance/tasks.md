# Tasks

Settled (m36): every task is done. The inheritance and claim-on-launch lease landed in PR #12 (`6c64aa784`), the task binding and the restart reclaim in `6f184bb3b`, and the M6 corpus with its five fault scripts was regenerated (`evidence/m6/README.md`, which drops the "not ported" note). Nobody had checked the boxes.

- [x] Add `parent_reservation_id` to `AdmissionRequest` and an `inherited`
      flag to `Reservation` in `crates/host-agent/src/resource.rs`.
- [x] Thread an optional parent reservation through `RunCtx`
      (`crates/host-agent/src/plan/runner.rs`) so the plan-execution
      dispatch closure in `plan_mcp.rs`/`host_recipe_mcp.rs` can present it
      on each node's `tools::dispatch` call.
- [x] Teach `Coordinator::admit` to honor a live, owner-matching parent
      reservation: return an inherited copy without evaluating `fits()`,
      mirroring `reservationOwnerCanInherit` (agent id match, task id match
      when the parent has one) and `validateParentReservation` (the durable
      record must still exist and be unexpired).
- [x] Teach `Coordinator::release` to no-op on an inherited reservation.
- [x] Replace the release-before-dispatch stopgap in `tools::dispatch`'s
      LIFECYCLE branch (`crates/host-agent/src/tools.rs`) with a
      claim-on-launch lease: the synchronous caller releases on return
      unless the spawned plan-execution thread claims the lease first; only
      the thread's own completion (success, failure, cancellation) releases
      a claimed lease.
- [x] Add the startup reclaim sweep: after task restoration
      (`crates/host-agent/src/app.rs`), release every durable reservation
      owned by a task whose restored status is now terminal.
- [x] Confirm `restore_snapshot` (`crates/host-agent/src/tasks.rs`) already
      forces a non-terminal restored status to `failed` (it does --
      `restore_working_task_comes_back_failed`); no change expected here,
      just confirm the reclaim sweep reads the post-restore status.
- [x] Re-run `host-plan-fault-scripts.restart-mid-plan-reconcile` at
      `--repeat 3` against the Go reference; it must stop failing.
- [x] Re-run the other four fault scripts (`retry-then-success`,
      `permanent-failure-with-compensation`, `readiness-never-true-timeout`,
      `cancel-mid-node`) to confirm no regression from replacing the
      release-before-dispatch stopgap.
- [x] `cargo fmt --all -- --check` and `cargo clippy --all-targets -- -D
      warnings` clean.
- [x] Regenerate M6 evidence against the new binary and run
      `make parity-verify-m6` to an actual reported pass.
- [x] Update `evidence/m6/README.md` and the M6 entry in
      `openspec/changes/reimplement-host-agent-in-rust/milestones.md` to
      drop "the resource-reservation lease around a launched run is not
      ported" once this lands.
