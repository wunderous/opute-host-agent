# Repository guidance

This repository is Opute Host Agent, implemented in Rust; it is the only
implementation. The Go agent was retired by decision D60 (owner, 2026-11-29).
Read `openspec/specs/` (start with `host-agent-contract/spec.md`), the active
changes under `openspec/changes/`, and `baseline/source-lock.json` before
implementation.

## Authority and scope

- The contract spec (`openspec/specs/`), the accepted OpenSpec changes and
  decisions, and the design docs (this file and
  `openspec/changes/archive/*-reimplement-host-agent-in-rust/`) define the behavior.
  The frozen v0.2.4 contract record (`baseline/inventory`,
  `baseline/source-lock.json`) settles what the spec words leave to it.
  Since decision D27 (owner, 2026-11-04) Go is not the authority: do not
  capture new Go baselines or compare Rust with Go. A behavior none of these
  sources decides is an owner question
  (`openspec/changes/archive/2026-11-07-rust-spec-authority/questions.md`); never guess it,
  from Go or from a tool name.
- Go v0.2.4 is the frozen contract record and the migration source: a host
  still on it upgrades by starting Rust on its state, and its published
  release stays available. No Go is built, run or compared otherwise. The
  committed parity evidence (m0–m12b, d25, m9) is the historical record and
  is not rerun.
- Implement no new product capability, endpoint, mode, provider, auth path,
  default, or user-visible policy without its own OpenSpec change and owner
  decision.
- Do not import or adapt the abandoned `wunderous/opute-host-agent-rs` port.
- Opute Platform owns intent, authorization, durable cross-host orchestration,
  routing, and semantic outcomes. Host Agent executes explicit typed work and
  reports observations. Preserve the exact opaque `OPUTE_REMOTE_AGENT_ID`.
- Preserve provider-neutral catalog authority, canonical resource identity,
  fail-closed admission, one plan executor, generation affinity, schema-driven
  redaction, cancellation, durable state, and MCP 2026-07-28 wire behavior.
- Treat public website, npm launcher, release artifacts, and install scripts as
  compatibility surfaces. `wunderous/host-agents` owns the launcher, the site
  and the release pins, and republishes this repository's releases unchanged.

## Work protocol

1. Name the spec requirements a change touches before making it. A gap in
   the spec gets an OpenSpec proposal and an owner question, not a Go
   lookup.
2. Identify invariant delta before changing a boundary. The Host Agent
   invariants are preserved. The cutover was gated by the spec-based evidence
   in `.agents/decisions/rust-cutover-parity-gate.json` as amended by D27; it
   is complete (D60).
3. Keep Rust modules few and ownership-focused. Do not translate Go package
   names one for one or add trait layers without a real boundary.
   Every capability, built-in or external, has a Service Definition, a
   Service Provider registered in the one service context, and a Consumer
   (owner decision D14, `openspec/specs/capability-seam/`).
   Built-in and external capabilities follow one architecture and differ
   only in distribution, trust and declared Go-observable contracts. M1–M7
   capabilities are revised onto the seam before M8 starts.
4. Verify with schema/catalog comparison, wire tests, durable-state migration
   tests, provider and recipe tests, release packaging, and isolated E2E runs.
   HTTP 200 or a green unit suite alone is insufficient.
5. Never mutate shared Incus, Kubernetes, tunnels, or deployment state merely
   to validate a planning artifact. Later live tests require their owning
   typed capabilities and shared-runtime lease.
6. Archive a change in the PR that checks its last task: run the pinned
   `openspec archive`, append it to `evidence/m36/archive-order.json`, and
   run `python3 evidence/m36/check_archive.py --write`. A MODIFIED delta of
   an older requirement is diffed against the current spec text first, since
   a delta written before a later decision reverts that decision. New
   journeys cite `openspec/specs/` paths.

Run `make spec-validate` for OpenSpec validation and the archive check.
Implementation tasks and evidence gates are in each change's `tasks.md`.
