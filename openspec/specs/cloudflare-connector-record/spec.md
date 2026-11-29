# cloudflare-connector-record Specification

## Purpose
Record every Cloudflare connector before anything is minted, and remove it with one teardown driven by that record.

## Requirements

### Requirement: Every connector has a durable record
Before it creates anything, an ensure that may mint a tunnel for a
connector (`ensure_cloudflared_tunnel` and its aliases, and
`opute.capability.public-ingress.ensure`) SHALL write
a record naming everything the call may create: its placement, target, tunnel
name, hostnames, connector units and files (owner decision D57). A tunnel
already recorded with a different connector SHALL be refused. The record
SHALL hold no secret. It SHALL be a mode 0600 file, written atomically, in a
mode 0700 directory beneath
`$XDG_STATE_HOME/opute/providers/com.opute.cloudflare/connectors`
(`~/.local/state` when `XDG_STATE_HOME` is unset). The result SHALL return
the record's reference, `connectorRef` (`endpointRef` for an HA endpoint). A
repeat ensure of the same tunnel SHALL keep the same reference.

#### Scenario: A host connector is ensured
- **WHEN** `ensure_cloudflared_tunnel` mints a dedicated tunnel for a host connector
- **THEN** a record exists before the tunnel is created, the result carries its `connectorRef`, and the record holds no run token

#### Scenario: The provider restarts
- **WHEN** the provider restarts between an ensure and its teardown
- **THEN** the teardown by `connectorRef` removes every connector, file, CNAME and tunnel the ensure created

### Requirement: One teardown removes what a record names
Removing a connector SHALL, in this order:
1. stop and remove every connector the record names, and its unit and token file;
2. delete its CNAMEs and its tunnel, retrying for up to 90 seconds while Cloudflare refuses because connections are still active (error 1022);
3. delete the record.

If a step fails, the record SHALL stay, and the call SHALL fail naming the
step. Failing to remove a file on this host is such a failure. A guest or
cluster the provider cannot reach is not: it counts as removed once
Cloudflare accepts the tunnel's deletion, which it refuses while that
connector still runs. `remove_host_exposure` and its aliases SHALL use the
record named by `connectorRef`, or else the record of the same tunnel name.
With no record they SHALL remove the connector from their arguments as
before, and an `endpoint` among them SHALL also remove what
`ensure_public_mcp_tunnel` installed. An ensure whose record and tunnel did
not exist before it, and that fails, SHALL run the same teardown on its
record before it returns its error. A repeat that fails SHALL leave what the
earlier call created.

#### Scenario: A container connector is removed
- **WHEN** `remove_host_exposure` names the `connectorRef` of a container connector
- **THEN** the connector's unit and token file are gone from the container, then the CNAME and tunnel are deleted, and the record is gone

#### Scenario: A connector cannot be placed
- **WHEN** an ensure mints a tunnel and then fails to place its connector
- **THEN** its error is returned after its connectors, CNAME, tunnel and record are removed

### Requirement: An HA endpoint is removed by its reference
The Cloudflare provider SHALL publish `opute.capability.public-ingress.remove`,
which takes `targetUri` and `endpointRef`. It SHALL remove the endpoint's
connector from every target the record names, then its CNAME and tunnel, then
the record. Called with an `endpointRef` it does not hold, it SHALL succeed
with `deleted: true` and the caller's `endpointRef`, and SHALL touch nothing.

#### Scenario: Removing an HA endpoint after a restart
- **WHEN** the provider restarts and `public-ingress.remove` is called with the reference an ensure returned
- **THEN** no target runs the connector, and the CNAME and tunnel are gone

#### Scenario: Unknown reference
- **WHEN** `public-ingress.remove` is called with a reference the provider does not hold
- **THEN** the result has `deleted: true` and `endpointRef` equal to the reference, and nothing is changed

### Requirement: A connector call is admitted before anything is minted
The provider SHALL check placement, scope, target and every required input
before its first Cloudflare API call, so a refused call creates nothing. A
host connector with no `endpoint` in scope `system` SHALL be refused. A host
connector with an `endpoint` in scope `system` SHALL be refused unless
`get_host_info` reports `agent.serviceScope` `system`.

#### Scenario: A system-scope host connector
- **WHEN** `ensure_cloudflared_tunnel` is called with placement `host`, no endpoint, and scope `system`
- **THEN** the call fails, and no record, tunnel or CNAME is created
