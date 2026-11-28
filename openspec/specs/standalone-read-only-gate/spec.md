# standalone-read-only-gate Specification

## Purpose
Decide which tools count as read, and refuse every other tool before any effect when the caller may not mutate (D10).

## Requirements

### Requirement: Standalone without mutations runs read tools only

For a caller whose grant does not include mutations
(`per-client-mutation-authority`, decision D55), the Host Agent SHALL run a
`tools/call` only when the tool's effect is `read`. For a tool the server
publishes in `tools/list`, the effect SHALL be the one in its published
descriptor. For a dispatchable tool the server does not publish, the effect
SHALL count as `read` only when the catalog source declares it; an effect
that is inferred because nothing was declared SHALL be treated as not
`read`. A tool the catalog source marks as a standalone mutation SHALL be
treated as not `read`, whatever its effect. The requirement keeps its D10
name: since `platform-neutral-host-agent`, every agent serves the one
profile D10 called standalone.

#### Scenario: Published non-read tool
- **WHEN** a caller without mutation authority calls any published tool whose descriptor effect is not `read`
- **THEN** the call returns the `mutation_refused` admission error, which names the grant that would admit it

#### Scenario: Published read tool
- **WHEN** a caller without mutation authority calls a published tool whose descriptor effect is `read`
- **THEN** the gate does not refuse the call

#### Scenario: Unpublished tool without a declared read effect
- **WHEN** a caller without mutation authority calls a dispatchable tool that is not published and whose effect is not declared `read`
- **THEN** the call is refused with the same error

#### Scenario: Unpublished tool with a declared read effect
- **WHEN** a caller without mutation authority calls a dispatchable, unpublished tool whose declared effect is `read`
- **THEN** the gate does not refuse the call

#### Scenario: Mutations allowed
- **WHEN** a caller whose grant includes mutations calls a tool
- **THEN** the gate refuses no tool

#### Scenario: Platform mode
- **WHEN** the agent starts with `OPUTE_AGENT_MODE=platform`, the former platform mode's setting
- **THEN** the setting has no effect, and the gate applies by each caller's grant

### Requirement: The gate refuses before any effect

A call refused by the mutation gate SHALL be refused after the catalog
revision check and argument decoding and before lifecycle routing, task
handling, resource binding, admission, and handler dispatch. It SHALL leave
no operation, plan run, invocation, reservation or task record and run no
host command.

#### Scenario: Refused call leaves no trace
- **WHEN** a caller without mutation authority calls every published non-read tool
- **THEN** the state store has no operation, plan run or invocation rows afterwards

#### Scenario: Stale catalog revision still wins
- **WHEN** a refused tool is called with a stale catalog revision
- **THEN** the call returns `catalog_revision_stale`, as it does for every tool

### Requirement: The gate does not change the catalog

The mutation gate SHALL NOT change the published catalog: names,
descriptors, effects, schemas, annotations and the catalog revision SHALL be
the same for every caller, whether or not its grant includes mutations.

#### Scenario: Catalog parity
- **WHEN** a caller whose grant includes mutations and one whose grant does not list the tools on one agent
- **THEN** both get the same `tools/list` result and catalog revision
