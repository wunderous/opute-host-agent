## REMOVED Requirements

### Requirement: The difference stays explicit in evidence
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: None: the refusal itself is stated by the requirement that remains.

## MODIFIED Requirements

### Requirement: Null arguments to a host-tunnel operation are refused without ending the provider
The Cloudflare provider SHALL treat a `tools/call` of
`opute.capability.tunneling.ensure-host-tunnel`, `ensure_cloudflared_tunnel`
or `create_cloudflare_tunnel` whose `arguments` is JSON `null` as a call with
no arguments, and SHALL refuse it with `bindingId and localTarget are
required`. The provider process SHALL keep serving (owner decision D28,
2026-11-07).

#### Scenario: A caller sends null arguments to the legacy alias
- **WHEN** a client calls `ensure_cloudflared_tunnel` with `"arguments": null`
- **THEN** the result is the error `bindingId and localTarget are required` and the next call on the same process is served
