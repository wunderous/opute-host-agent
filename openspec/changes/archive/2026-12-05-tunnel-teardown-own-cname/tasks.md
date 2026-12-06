## 1. Decision

- [x] 1.1 Obtain the owner's answers to Q1–Q3 (`questions.md`) and record them as D67 in the milestones register.

## 2. Implementation

- [x] 2.1 Removing a dedicated tunnel deletes a hostname's CNAME only when it points at that tunnel, or, when the tunnel
  is already gone, at a tunnel that no longer exists; every other CNAME stays.
- [x] 2.2 Unit test: a CNAME to the tunnel is deleted; one to another tunnel or to another target stays; with the
  tunnel gone, one to a missing tunnel is deleted and one to an existing tunnel stays.

## 3. Evidence

- [x] 3.1 Failing first: journey `m51.move` on the 0.7.2 agent (run `m51-before`) loses the moved hostname when the
  first tunnel is removed ("No address associated with hostname").
- [x] 3.2 `make fuzz`, `rust-check`, `rust-suites`, `e2e-test`, `spec-validate`.
- [x] 3.3 Build `rust-0.7.4-rcN` and run journey `m51.move` on the dev VM (gate `e2e-tunnel-move`): e2e-7's public site
  comes up at e2e-c13-<run> behind tunnel A; tunnel B takes the hostname; removing A keeps the CNAME on B and the site
  answers; removing B deletes the CNAME; the rest of e2e-7 runs through the teardown recipe. Passed on run `m51-r1`
  (`rust-0.7.4-rc1`, `2cb69c7a0`).

The change is archived in the PR that checks the last task.
