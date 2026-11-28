## REMOVED Requirements

### Requirement: A corrupt zstd block fails like Go, with the decoder's own text
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: Replaced by "A corrupt zstd block fails with the decoder's own text".

### Requirement: The difference is declared, isolated and pinned
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: None: the error text itself is the requirement.

## ADDED Requirements

### Requirement: A corrupt zstd block fails with the decoder's own text
When `extract_host_archive` meets a corrupt compressed zstd block, the Host
Agent SHALL fail the call with an error result whose text starts with
`extract host archive: ` (owner decision D20). The text after that prefix is
the decoder's own description and is not contract. Every frame-level fault
SHALL keep the text the v0.2.4 contract record holds: a bad magic number,
truncation, a skippable frame, concatenated frames, trailing bytes, and every
tar fault.

#### Scenario: Corrupt literals in a compressed block
- **WHEN** an archive whose first compressed block has a corrupt Huffman table is extracted
- **THEN** the call fails with a text that starts with `extract host archive: `

#### Scenario: Frame-level faults keep the recorded text
- **WHEN** the archive is truncated, has a bad magic number or has a truncated skippable frame
- **THEN** the error text equals the recorded text exactly
