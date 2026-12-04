## 1. Decision

- [x] 1.1 Obtain the owner's answers to Q1–Q4 (`questions.md`) and record them as D64 in the milestones register.

## 2. Implementation

- [x] 2.1 Retry a restore that fails at `provider_connect` or `manifest_fetch` in the background, with waits doubling
  from 1 s to 30 s, until the generation is restored, stops being active, or the agent stops.
- [x] 2.2 Activation and a late restore take one lock. Stopping the agent waits for an attempt in progress and ends
  the retry.
- [x] 2.3 Unit tests: the host-platform provider starts after the agent and is restored without a restart; stopping
  the agent ends a pending retry.

## 3. Evidence

- [x] 3.1 `make fuzz`, `rust-check`, `rust-suites`, `e2e-test`, `spec-validate`.
- [x] 3.2 Build `rust-0.7.1-rcN` and run journey `m48.late-provider` on the dev VM (gate `e2e-late-provider`):
  e2e-7's site comes up, the agent restarts while both providers are stopped and lists none of their tools, the
  providers start, and without another agent restart both are restored, their tools listed and the tunnel probed
  routed. The rest of e2e-7 runs on the restored providers. Passed on run `m48-r1` (`rust-0.7.1-rc1`, `33fa7d342`).

The change is archived in the PR that checks the last task.
