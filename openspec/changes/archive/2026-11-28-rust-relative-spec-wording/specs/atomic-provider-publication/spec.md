## MODIFIED Requirements

### Requirement: Failed provider publication preserves prior family owners
The Host Agent SHALL validate a candidate's schemas and prepare its family displacement before committing publication changes. A failed candidate publication SHALL retain the previous registry, published catalog, executable bindings, remembered manifests, and MCP projection (owner decision D16).

#### Scenario: Invalid schema competes for an existing capability family
- **WHEN** provider Alpha owns a family and provider Beta attempts publication in that family with an invalid schema
- **THEN** publication fails and Alpha's operation remains in every prior publication projection

#### Scenario: Unrelated publication follows a failed replacement
- **WHEN** provider Gamma publishes another family after Beta's rejected replacement
- **THEN** Alpha remains available and Gamma's successful publication does not expose delayed displacement from the failed attempt
