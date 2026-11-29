## REMOVED Requirements

### Requirement: The refusal difference remains explicit in evidence
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: None: the refusal itself is stated by the requirement that remains.

## MODIFIED Requirements

### Requirement: Null provider input-request entries are refused without a panic
The Host Agent SHALL refuse a provider tool result whose otherwise type-valid raw input-request map contains a null value with the decode error `nil InputRequest entry`. It SHALL NOT fulfill any input request from that refused result. The refusal SHALL leave the decoder available for later well-formed results (owner decision D17, 2026-10-12).

#### Scenario: Provider supplies a null input request
- **WHEN** a provider result contains `{"inputRequests":{"fixture-request":null}}`
- **THEN** the agent returns `nil InputRequest entry` without a panic and does not fulfill input requests from that result

#### Scenario: Well-formed result follows a refusal
- **WHEN** a valid roots, elicitation, or sampling input request follows a refused null entry
- **THEN** the same decoder accepts it
