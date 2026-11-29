# Rust-relative spec wording

## Why

16 specs archived in m36 stated their behavior relative to the pinned Go agent: "as Go does", "matches the pinned
Go executables", "Go names remain accepted until cutover", and requirements whose only content was how a Go-vs-Rust
comparison masks a declared divergence. Since decision D27 (2026-11-04) Go is not the authority and parity is not
rerun, so those sentences point at a comparison nobody runs. The owner accepted Q-M36-2 (2026-11-28): restate each
as Rust behavior and keep the former names accepted.

## What Changes

Wording only. Each restated requirement says what 0.5.6 does, checked against the code named in `tasks.md`.
- Behavior requirements drop their Go comparison and keep their decision id.
- Requirements that only described a Go-vs-Rust divergence mask are removed; the parity evidence stays as history.
- The former tool names, the `wslGpuLibs` field and the former OCI selector values stay accepted as hidden aliases,
  as 0.5.6 accepts them. Retiring them is a contract change and needs its own change.
- `provider-executables` states the release set 0.5.6 ships: Rust providers built from this repository, no Go.
- `state-directory-writer-lock` keeps its requirement name, which committed journeys cite.

## Impact

No code, default, tool, schema or published artifact changes.
