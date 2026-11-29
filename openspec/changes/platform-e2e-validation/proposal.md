# Validate the Host Agent against Opute Platform

Status: **waiting on a Platform staging environment** (owner decision D60, 2026-11-29). This is task 5.3 of
`reimplement-host-agent-in-rust`, moved here when that change was archived, and the gate `e2e-5` in
`evidence/e2e/gates.json`.

## Why

Every other cutover check ran on the agent alone: the e2e journeys on the dev VM, the contract suites, the
clean-machine installs and the published package's canary. No run has exercised the agent with Opute Platform:
enrollment, routing, the authorization boundary between Platform and the agent, and the separation of semantic
outcomes. D28 made `e2e-5` cutover evidence "once Platform staging exists". The Platform repository has none, so the
owner moved the check out of the Rust reimplementation, which is complete, into this change.

## What Changes

Nothing in the agent. This change holds one validation task and its gate. If the run finds a defect, its fix is a
change of its own.

## Impact

- **Needs:** a Platform staging environment and a dedicated validation identity (D5): an `OPUTE_REMOTE_AGENT_ID` and
  credentials that the owner provisions. The agent never receives Platform credentials from a journey's text.
- **Unblocks:** `e2e-5` and the readiness item of the same name.
- **Does not block:** releases. Every host already runs a Rust release.
