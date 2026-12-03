## 1. Decision

- [x] 1.1 Obtain the owner's answers to Q1–Q4 (`questions.md`) and record them as D63 in the milestones register.

## 2. Implementation

- [x] 2.1 Remove alias resolution from the catalog (`Snapshot::find`, `callable_host_tool_names`), built-in dispatch,
  plan capabilities and the Go-value acceptance in schema validation. Tests show each former tool name, field and
  value is refused, through `tools/call`, through a plan and through a provider callback.
- [x] 2.2 Add `reconcile_serving_assignment`'s `runtime` to the D23 value map.
- [x] 2.3 Remove `cloudflared` from the known resource types. A test shows a `cloudflared` URI is refused.
- [x] 2.4 Error text names published tools. The Cloudflare connector calls the published cluster tools.
- [x] 2.5 Re-pin the catalog revisions. The seam verifier passes with no new mask.

## 3. Evidence

- [x] 3.1 `make fuzz`, `rust-check`, `rust-suites`, `e2e-test`, `spec-validate`.
- [x] 3.2 Build `rust-0.7.0-rc2` and run journey `m47.one-name` on the dev VM (gate `e2e-one-name`, run `m47-r5`):
  - `tools/list` holds no former name and no former value;
  - each former tool, field and value is refused;
  - 0.6.0 state holding a tunnel at an `e2e-c*` name upgrades to the candidate, and its tunnel still probes routed.
- [x] 3.3 Rerun e2e-7 on the candidate: `m47.one-name` runs e2e-7's site flow and its requirements on the candidate after the upgrade (run `m47-r5`).

The change is archived, and 0.7.0 is published, in the PR that checks the last task.
