## 1. Decision

- [x] 1.1 Obtain the owner's answers to Q1–Q3 (`questions.md`) and record them as D65 in the milestones register.

## 2. Implementation

- [x] 2.1 The preflight of a node with an action treats admission's "resource not found" refusal of its read as an
  effect not in place and runs the action; every other preflight error fails the node as before.
- [x] 2.2 Unit tests: an absent resource's preflight runs the action and the node applies; a refusal for another
  tenant, or with another code, still fails the node.

## 3. Evidence

- [x] 3.1 `make fuzz`, `rust-check`, `rust-suites`, `e2e-test`, `spec-validate`.
- [x] 3.2 Build `rust-0.7.2-rcN` and run journey `m49.rerun` on the dev VM (gate `e2e-rerun`): e2e-7's site recipe
  first runs with a guest image that does not exist and fails at its guest; e2e-7's own run then finds the staged
  context in place, creates the guest, and brings the public site up; the rest of e2e-7 runs through the teardown
  recipe. Passed on run `m49-r1` (`rust-0.7.2-rc1`, `9687fe62a`).

The change is archived in the PR that checks the last task.
