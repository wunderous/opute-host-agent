# neutral-resource-types Specification

## Purpose
Keep one resource type per kind of resource, named without a vendor (D63).

## Requirements

### Requirement: No resource type names a vendor's tool
The known resource types SHALL NOT include `cloudflared`; a tunnel's type is
`tunnel` (owner decision D63). A resource URI or a catalog binding naming
`cloudflared` SHALL be refused as an unknown resource type. No stored record
is rewritten, since no Host Agent build writes a `cloudflared` URI.

#### Scenario: A URI naming the former type
- **WHEN** a call or a provider manifest names the resource type `cloudflared`
- **THEN** it is refused as an unknown resource type, exactly as any type the agent does not know

#### Scenario: State from 0.6.0 starts
- **WHEN** 0.7.0 starts on a 0.6.0 state directory that holds a tunnel
- **THEN** it starts without a migration error, and the tunnel's probe still reports it routed
