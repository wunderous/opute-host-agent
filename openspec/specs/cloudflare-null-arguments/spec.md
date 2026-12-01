# cloudflare-null-arguments Specification

## Purpose
Refuse null arguments to host-tunnel operations without ending the provider.

## Requirements

### Requirement: Null arguments to a host-tunnel operation are refused without ending the provider
The Cloudflare provider SHALL treat a `tools/call` of
`opute.capability.tunneling.ensure-host-tunnel` whose `arguments` is JSON
`null` as a call with no arguments, and SHALL refuse it with `bindingId and
localTarget are required`. The provider process SHALL keep serving (owner
decision D28, 2026-11-07).

#### Scenario: A caller sends null arguments
- **WHEN** a client calls `opute.capability.tunneling.ensure-host-tunnel` with `"arguments": null`
- **THEN** the result is the error `bindingId and localTarget are required` and the next call on the same process is served
