# dns-security Specification

## Purpose
Set a zone's CAA records and DNSSEC through a provider-neutral capability, without general record editing (D62).

## Requirements

### Requirement: The DNS security capability sets CAA records and DNSSEC only
The Host Agent SHALL define `opute.capability.dns-security.v1` with the
operations `opute.capability.dns-security.ensure-caa-records`,
`.get-caa-records`, `.remove-caa-records`, `.ensure-signing` and
`.get-signing-status`, each of resource kind `dns-zone` and each taking the
zone as its `zone` argument. No operation SHALL take a record type or an
argument outside its schema, change any record other than CAA records, or
change any zone setting other than signing. No operation SHALL turn signing
off. Inputs a provider needs beyond these arguments SHALL come from its
activation.

#### Scenario: No provider is active
- **WHEN** a client calls `opute.capability.dns-security.ensure-signing` and no active provider offers the capability
- **THEN** the name is unknown to the catalog and nothing is changed

#### Scenario: A zone the provider doesn't serve
- **WHEN** a client calls any of the five operations for a zone the active provider does not serve
- **THEN** the call is refused before any record or setting is read or changed

### Requirement: CAA records the agent did not set are never replaced
The provider SHALL keep in its durable state the CAA set it last wrote at
each name, including what it wrote before a later step failed. Ensuring or
removing CAA records SHALL be refused, naming the records, while the name
holds a CAA record outside that set. Reading SHALL mark each record as set
by the agent or not.

#### Scenario: A foreign CAA record
- **WHEN** `ensure-caa-records` is called for a name that already holds a CAA record the agent did not write
- **THEN** the call is refused, the refusal names that record, and no record is changed

#### Scenario: The same input twice
- **WHEN** `ensure-caa-records` is called twice with the same input
- **THEN** the second call changes nothing and reports `changed: false`

### Requirement: DNSSEC status names the registrar step
`ensure-signing` SHALL turn signing on for a zone whose signing is off, and,
like `get-signing-status`, SHALL report `status` as `off`, `pending` or
`active`, the provider's own status word, and the zone's DS record once it
is signed. `pending` SHALL mean the zone is signed and its parent does not
yet publish the DS record, and SHALL come with the step to add it at the
registrar. Signing that the provider is turning off SHALL NOT be turned back
on.

#### Scenario: Signing on before the registrar has the DS record
- **WHEN** `ensure-signing` turns signing on for a zone whose parent has no DS record for it
- **THEN** it reports `pending`, `changed: true`, the DS record and the registrar step

#### Scenario: A credential without the permission
- **WHEN** the provider's API refuses a read or change for a missing permission
- **THEN** the call fails with the provider's refusal and the permission it needed, and no credential appears in the result or the audit row
