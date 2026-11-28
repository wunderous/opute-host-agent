# m36: the spec says what ships

Goal (2026-11-28): make `openspec/specs/` state the behavior 0.5.6 ships, so the spec AGENTS.md names as the authority
is the one a reader finds. This round changed spec text only. Code, defaults and tools are untouched.

## Before and after

| | Before (`be5846e55`) | After |
| --- | --- | --- |
| Specs in `openspec/specs/` | 1 (`host-agent-contract`, 10 requirements) | 68 (133 requirements) |
| Active changes | 72 (62 with every task checked) | 2 |
| Archived changes | 3 | 75 (72 archived in m36, 2 of them new) |
| `make spec-validate` | 73 items pass | 70 items pass, plus [`check_archive.py`](check_archive.py) |

Every change is listed in [`inventory.md`](inventory.md): its tasks, the specs it touches, how its open tasks were settled,
and its archive step.

The two changes still active:
- **`reimplement-host-agent-in-rust`**: the cutover and Go retirement are still open. That covers WSL2 (no Windows
  runner), e2e-5 (no Platform staging), and task 6.4 (retirement, a separate decision).
- **`secure-oauth-issuance`**: its spec states three things 0.5.6 does not do (owner question Q-M36-1).

## How it was done

1. **Inventory.** For each change: its tasks, its delta operations, and their targets. Three requirements were
   modified by more than one change.
2. **Open tasks settled** (25 tasks in 8 changes), each with evidence written into its `tasks.md`.
   - Done, with evidence: gate runs (`m28-r1`), commits, the M8b/M8c closing captures, and the owner's sign-off on 0.4.0
     in packet 7.6 (the owner holds all four roles).
   - Done but never checked off: all 12 tasks of `plan-reservation-inheritance`, which landed in PR #12 and `6f184bb3b`.
   - Nothing was assumed: the one sign-off cited is recorded in the packet.
3. **Archived** with the pinned `openspec archive`, in the order of each change's first commit. Each new spec got a
   written Purpose: strict validation refuses the placeholder the tool writes.
4. **Checked.** `check_archive.py` runs in `make spec-validate`, so CI's `spec` job runs it. It:
   - replays every archived delta in the recorded order, last writer wins, and fails when a requirement is missing,
     differs from its delta, or appears twice;
   - fails when a requirement from before m36 is lost;
   - fails when a MODIFIED delta of a requirement from before m36 isn't listed as reviewed;
   - fails when a committed journey's requirement reference doesn't resolve;
   - fails when [`coverage.json`](coverage.json) is out of date.

   Three canaries were caught: the rollback window put back to 14 days, a requirement deleted, and a requirement
   duplicated.
5. **Nothing else moved.**
   - Every e2e gate verifies as before; e2e-5 is blocked, as on main.
   - `make e2e-test` (67 + 24 tests) and `make parity-test` (230) pass.
   - `cutover-readiness` prints exactly what it printed before m36.

## Findings (all in the spec tree; no product defect)

| # | Finding | Resolution |
| --- | --- | --- |
| A1 | `standalone-read-only-gate` (D10) and `redact-unmarked-projections` (D13) modified contract requirements that the D27 rewrite (2026-11-07) had already restated. Archiving them would have overwritten the newer text with Go-relative wording. | Their stale contract deltas were dropped before archiving, with a note in each proposal. |
| A2 | `platform-neutral-host-agent` was written before D54 (2026-11-23). Archived as written, it put the 14-day rollback window back into "Cutover requires specification-based evidence". The readiness item `rollback-window` would have failed. | Found by diffing each MODIFIED against the text from before m36. The archived delta and the spec now carry D54's 5 minutes. The check now requires each such modification to be listed as reviewed. |
| A3 | Six requirement references in committed journeys don't match a spec by name: a requirement 0.4.0 removed (3 journeys), two draft names, and a wrong delta path in `make_e2e6.py`. The journeys are pinned by their receipts. | Mapped in `archive-order.json`. The next journey regeneration should cite `openspec/specs/` paths and current names. |
| A4 | The gate spec still required standalone mode, `OPUTE_STANDALONE_ALLOW_MUTATIONS` and a platform mode. `per-client-mutation-authority` says the agent never reads that variable, so the tree contradicted itself. Three more specs named modes 0.4.0 removed. | New change `mode-free-spec-wording` restates them in D55's and the one profile's terms. It is checked against `catalog::standalone_read_only`, `tools::call`, `tests/mutation_authority.rs` and journeys `e2e1.admission` and `mutations.callers`. Requirement and scenario names are kept, so journey references still resolve. |
| A5 | D52 applied to 0.3.0 only, but its spec states the in-process probe token for every release. 0.4.0 to 0.5.6 mint as the configured client and report `unverified` without one (N4), and N4 was in a design doc only. | New change `self-probe-follows-n4` restates the requirement as N4, keeping D52 for 0.3.x. It is checked against `mcpprobe.rs`, `hostpublic.rs` and their test. |
| A6 | 38 of 133 requirements, in 22 specs, have no journey and no Rust test named in their change's tasks. Most were proven by the Go parity captures, which D27 made historical. | Listed below; not fixed here. Each needs a Rust test or journey before it is next relied on. |
| A7 | Changes were never archived when their work was done, so the spec drifted for two months. | The check makes the order and the replay explicit. A rule for archiving on completion is owner question Q-M36-3. |

Specs with requirements that no journey or named test covers (A6):
- atomic-provider-publication, audit-retention (1 of 2), bound-relay-request-body (1 of 2), capability-seam
- cloudflare-connector-token-file, cloudflare-null-arguments, core-http-proxy, evidence-redaction, host-artifacts
- k3s-join-material, launcher-workload-slice, provider-executables, provider-input-refusal
- refuse-before-operation-record, resource-id-unicode-whitespace, runtime-activation, self-probe-in-process-token
- state-directory-writer-lock (2 of 3), tailscale-ha-endpoint, unadmitted-callback-task-record, write-only-relay-token
- zstd-corrupt-block-error-text

`coverage.json` has the full map. A test can exist without being named in a task, so this is an upper bound.

## Owner questions

- **Q-M36-1, OAuth issuance.** `secure-oauth-issuance` stays active because its spec states three things 0.5.6 does not
  do:
  - providers get `OPUTE_HOST_AGENT_CLIENT_ID` and `OPUTE_HOST_AGENT_CLIENT_SECRET_FILE` (task 4.2; not in the code);
  - approval through an `approve_oauth_authorization` admin tool "published with the catalog" (task 4.1; not
    published);
  - in-process self-probe tokens (task 4.3; N4 does otherwise).

  My recommendation: restate the spec as 0.5.6 behaves, archive it, and move 4.1 and 4.2 to a proposal of their own
  if they are still wanted, since publishing them is a product change.
- **Q-M36-2, Go-relative requirements.** 16 specs state their behavior relative to the pinned Go agent:
  - byte-identical provider executables;
  - seam reruns against Go;
  - "declared divergence" and "fails like Go";
  - "Go names remain accepted until cutover": the cutover happened in 0.3.0, and 0.5.6 still accepts those names.

  Since D27, Go is not the authority and parity is not rerun. My recommendation: restate each as Rust behavior, keeping
  the aliases as accepted. Retiring the aliases would be a contract change.
- **Q-M36-3, AGENTS.md.** It still says the repository "is planning-only until the OpenSpec change is reviewed". My
  recommendation: drop that sentence, repoint its link to `three-role-capability-seam` at `openspec/specs/capability-seam`, and add that a change is archived in the PR that checks its last task, with
  `evidence/m36/archive-order.json` extended, and that new journeys cite `openspec/specs/` paths.

## Owner answers (m36b, 2026-11-28)

The owner accepted all three recommendations.

| | Before m36b | After |
| --- | --- | --- |
| Specs | 68 (133 requirements) | 69 (131 requirements) |
| Active changes | 2 | 2 (`reimplement-host-agent-in-rust`, and the new `oauth-approval-tool-and-provider-credential`, not accepted) |
| Requirements with no journey and no named test | 38 | 31 |

- **Q-M36-1.** `secure-oauth-issuance` was restated to 0.5.6 and archived. Each requirement was checked against
  `oauth.rs`, `transport::token_endpoint` and the `oauth::tests` its `tasks.md` names.
  - Machine clients come from `OPUTE_OAUTH_CLIENTS`; `opute-mcp-host` is gone.
  - Approval is through the `oauth` CLI only.
  - A token's audience is the canonical URI of the request that asks for it; through a tunnel, that is the public
    endpoint.
  - Self-probes follow N4.
  - Its Go-relative contract delta was dropped, as in A1.
  - Tasks 4.1 and 4.2, never built, moved to `oauth-approval-tool-and-provider-credential`. That change stays
    active and not accepted until the owner decides whether either part is wanted.
  - Journey `e2e1.auth` cites the old requirement name and is mapped in `archive-order.json`.
- **Q-M36-2.** `rust-relative-spec-wording` (wording only) restated the 16 specs as Rust behavior.
  - The 22 requirements whose only content was a Go comparison or a parity mask were removed.
  - The former tool names, the `wslGpuLibs` field and the former OCI selector values stay accepted. Retiring them
    needs its own change.
  - `provider-executables` states the Rust release set, and the writer lock keeps the requirement name that
    journeys cite.
  - The 7 fewer uncovered requirements are all removed ones; no requirement gained a test or a journey here.
- **Q-M36-3.** AGENTS.md now:
  - drops "planning-only";
  - points at `openspec/specs/` and `capability-seam`;
  - adds work-protocol rule 6: archive in the PR that checks the last task, diff older MODIFIED deltas first, and
    cite `openspec/specs/` from new journeys.
- **Check changes.**
  - `check_archive.py` now carries a renamed requirement's text under its new name.
  - Changes listed in `wordingOnly` add no tests to coverage: they name tests for every spec they touch at once.
    With that rule, m36's own counts are unchanged.

Remaining Go mentions in `openspec/specs/` (outside the contract spec) describe the migration from Go state, the
release set without Go, and one parenthetical in `plan-reservation-inheritance`.

## Not changed

- No product code, default, tool, schema or published artifact.
- Committed journeys and receipts: their hashes pin them.
- AGENTS.md (its one link to an archived change is part of Q-M36-3), the site VM, any lease or shared runtime.
- The cutover packet and the migration change's other files: only the targets of 74 links to changes now under
  `archive/` were rewritten, with no wording changed. `docs/engineering.md`'s one such link now points at the
  `capability-seam` spec. One link that was already broken (`evidence/m5/unknown-projection/owner-decision.md`)
  is left as it was.
- `cutover-readiness` still reports `candidate`, `contract-suites`, `seam` and `arm64-clean-install` as stale. That was
  already true on main before m36, from source changes since `m28-r1`, and it is not a CI gate.
