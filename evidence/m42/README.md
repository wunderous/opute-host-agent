# m42: the Rust agent is complete, and Go is retired

On 2026-11-29 the owner asked to finish `reimplement-host-agent-in-rust` and retire the Go agent (decision D60). The
owner also answered the two platform questions: WSL2 is out of scope and accepted as a gap, and the Platform E2E run
moves to its own change. This round:
- closed each open task with its evidence;
- retired Go in `wunderous/host-agents` and in this repository;
- archived the change.

## The open tasks

| Task | Evidence | Verdict |
| --- | --- | --- |
| 0.2 Inventory the Go public surfaces | The frozen v0.2.4 record in `baseline/`. D27 ended Go comparison, each public surface is a spec requirement, and m41 gave every requirement evidence (`withoutJourneyOrNamedTest: 0`). | closed: superseded by D27 |
| 4.1 Host primitives and domain operations | 8a–8f done (m8a–m8f gates); the seam verifier reports no gap. The three WSL tools are unverified at T2 for want of a WSL2 runner. | closed: WSL2 is an accepted gap (D60) |
| 5.1 Packaging, install and npm launch path | Linux clean machines (m10, m13b-r1), arm64 (`evidence/cutover/arm64/receipt.json`), the npm launch path from a packed tarball. Every release from 0.3.0 to 0.5.8 was published with the read-only canary run against the published package. | closed: WSL2 is an accepted gap, and no Windows artifact ships (D60 closes D3) |
| 5.2 Public tutorial, catalog and site | Every release from 0.3.0 to 0.5.8 was published and its catalog promoted on the site, which the site VM serves (0.5.8 since 2026-11-29). First success: `e2e9.readme` on the published package (gate `e2e-readme`, m33-r3), and CI's `readme-quickstart` on every PR. | closed |
| 5.3 Platform registration, routing and authorization | No Platform staging environment exists. | moved to [`platform-e2e-validation`](../../openspec/changes/platform-e2e-validation/proposal.md), gate `e2e-5` (D60) |
| 6.1 Differential Go/Rust suites | D27 replaced them with the spec-based gates. The cutover evidence D28 named is all present except `e2e-5`: the e2e gates, the contract suites (`make rust-suites` in CI), and conversion and rollback (e2e4.cutover, the m21 upgrade chain, m42.cutover). | closed: superseded by D27 |
| 6.2 Cutover and rollback rehearsal with a bounded window | D54: a 5-minute window. Rehearsed again on the published 0.5.8 below. | closed |
| 6.4 Retire Go and decide release and site ownership | D60; [host-agents#55](https://github.com/wunderous/host-agents/pull/55). host-agents owns the launcher, site and release pins and republishes this repository's releases unchanged (since m26). | closed |

## The cutover on 0.5.8 (gate `e2e-cutover-058`)

e2e4.cutover last ran on 0.5.0 (m28-r1). With Go retired, a host still on Go v0.2.4 upgrades straight to the
current release, so the journey was run once more on the published 0.5.8:
- **Generator:** `evidence/e2e/journeys/make_m42.py`. It is e2e4.cutover with the 0.5.8 release in place of 0.5.0;
  the m28 journey and gate stay as pinned.
- **Setup:** the dev VM was rebuilt from `rust-0.5.8-rc1` (`E2E_VERSION=0.5.8 devvm.py build`). That set is
  byte-identical to the published v0.5.8. The 0.5.7 image is kept aside under `.parity/e2e/`.
- **Run:** `m42-r1`, first attempt, pass. `verify.py --gate e2e-cutover-058` passes.

What it proves:
- **Real history and work in flight:** a Go v0.2.4 install does a completed cross-domain plan with its guest and
  database, a failed plan and a completed task. It is stopped with a working task and an open synchronous call.
- **Forward:** 0.5.8 serves Go's state on the same instance root. Counts and ids reconcile per table and every record
  reads back with its status. The working task comes back cancelled with Go's shutdown message.
- **Identity and the writer lock:** the agent ID is `e2e-devvm-agent` throughout. Go refuses to start beside the
  serving 0.5.8, and 0.5.8 refuses beside the serving Go, each with the decided line, while the first keeps serving.
- **Rollback:** after 0.5.8 does new work, Go v0.2.4 reads every operation and plan run, the Rust-era ones included,
  with the status 0.5.8 last reported.

Timing, from the step durations in the transcript:

| Stretch | Duration |
| --- | --- |
| Rollback: stopping 0.5.8 until Go v0.2.4 serves | 1.8 s, well inside D54's 5 minutes |
| Forward: stopping Go until 0.5.8 serves | 92 s. Almost all of it is Go's own stop, which drains the in-flight call and cancels the working task; 0.5.8 then serves in about 1 s. |

## Go retired

**[host-agents#55](https://github.com/wunderous/host-agents/pull/55)**, merged as `b32eafad`:
- **Removed:**
  - `cmd/`, `internal/`, `pkg/`, `plugins/`, `test/`, `go.mod`/`go.sum`, `.golangci.yml` and the Go Makefile
    targets;
  - the Python checks and decisions that read Go source, and the Go anchors in the site parity decision;
  - Go-only guidance: the Cordis guide, three skills, the command catalog and the provider runbook.
- **CI:** no Go. It runs `check-site`, which includes the launcher canary on the pinned 0.5.8 binary, and the launcher
  tests. A new step performs Publish's release path without publishing: it checks the pin, verifies the nine pinned
  files and renders the release notes (`scripts/release_notes.js`, now shared with Publish). It also runs
  `standalone-smoke`. Every step passed on the PR.
- **Publish:** only republishes a pin. A tag without one fails, and pushes to main no longer build Go.
- **Site image:** no Go setup or Go trigger paths.
- **Docs:** README, AGENTS.md, CONTRIBUTING and the site's architecture, concepts, recipes, install and OpenAPI pages
  describe the Rust agent. The install and OpenAPI pages no longer list Go's retired `platform` mode on port 3004.
- **Kept:**
  - every published Go release (v0.2.x on GitHub and npm);
  - `schemas/`, `contracts/` and `catalog-meta.json`, which are data, not Go;
  - the ADRs, RFCs, plans and OpenSpec history.
- **Go tests not ported:** `test/standalone` built the Go binary, or in CI was given the Go-built artifact. The Rust
  binary's same surfaces are covered here by `rust-suites`, the e2e journeys and `readme-quickstart`, and in
  host-agents by the launcher canary on the pinned binary.

**This repository:**
- **AGENTS.md:** Rust is the only implementation, and v0.2.4 is the frozen record and the migration source.
- **Makefile:** the targets that built or ran Go are removed. Their evidence is the historical record, and those
  targets already failed without a Go run. `tools/parity/README.md` says what still runs.
- **Archive:** `reimplement-host-agent-in-rust` is archived, with its in-change links rewritten for the archive depth.
  `platform-e2e-validation` holds `e2e-5`.

## Checks

- `make rust-check`, `make rust-suites`, `make e2e-test` and `make spec-validate` pass.
- host-agents CI passes, and so do `make check-site`, `npm test` and the new release step, run locally.

## Not changed

No product code, tool, default, catalog entry or spec requirement changed, and no release, tag or site deployment was
made. Merging host-agents#55 rebuilt the site image as usual; deploying it is a separate step.
