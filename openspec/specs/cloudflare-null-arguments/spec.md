# cloudflare-null-arguments Specification

## Purpose
Refuse null arguments to host-tunnel operations without ending the provider.

## Requirements

### Requirement: Null arguments to a host-tunnel operation are refused without ending the provider
The Cloudflare provider SHALL treat a `tools/call` of
`opute.capability.tunneling.ensure-host-tunnel` or its hidden alias
`ensure_cloudflared_tunnel` whose `arguments` is JSON `null` as a call with
no arguments, and SHALL refuse it with `bindingId and localTarget are
required`. The provider process SHALL keep serving (owner decision D28,
2026-11-07). `create_cloudflare_tunnel` was never published and is not
dispatched (D62).

#### Scenario: A caller sends null arguments to the legacy alias
- **WHEN** a client calls `ensure_cloudflared_tunnel` with `"arguments": null`
- **THEN** the result is the error `bindingId and localTarget are required` and the next call on the same process is served
