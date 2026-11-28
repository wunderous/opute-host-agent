# The public-MCP connector's self-probe follows N4

Status: **spec text only (m36, 2026-11-28)**. No behavior change: this
writes down what 0.4.0 to 0.5.6 do under the owner's answer N4
(`platform-neutral-host-agent` design, adopted 2026-11-08).

## Why

D52 (`self-probe-in-process-token`, goal m21) made the 0.3.0 connector probe
its origin and public endpoint with a token minted in the agent's own store.
Its tasks say the fix applies to 0.3.0 and that `rust-0.4.0` keeps its N4
probe, but its spec states the in-process token for every release. Archived
as written (m36), `openspec/specs/` says 0.5.6 never calls its token endpoint
for a probe. 0.5.6 does: `hostpublic.rs` and `mcpprobe::probe_authenticated`
mint with `client_credentials` as the first client in `OPUTE_OAUTH_CLIENTS`,
and with none configured they report the endpoint `unverified` and send
nothing. N4 is in the design doc only, so no spec stated it.

## What Changes

The requirement is renamed and restated as N4, with D52 kept for the 0.3.x
releases. No journey cites it by name. Its scenario names stay, because
OpenSpec matches a MODIFIED block's scenarios by name.

## Evidence

- `mcpprobe::tests::without_a_machine_client_a_probe_reports_unverified_and_sends_nothing`.
- `hostpublic.rs`: an `unverified` origin does not fail the connector call.
- `e2e4.upgrade-chain` (run `m21-r2`): the 0.3.0 probe succeeds before the
  upgrade and after the rollback from 0.4.0.
