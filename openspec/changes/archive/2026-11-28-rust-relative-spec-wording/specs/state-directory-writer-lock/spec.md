## REMOVED Requirements

### Requirement: Go and Rust refuse each other identically
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: None: rollback goes to the previous Rust release (D54), and every release takes the same lock under the requirement that remains.

### Requirement: Go leads, Rust follows the pinned release
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: None: the lock shipped; the order it landed in is history.

## MODIFIED Requirements

### Requirement: One running agent per instance state
Under decision D25 (option A), the Host Agent SHALL take an exclusive, non-blocking lock on `host-agent.lock` in each of its state roots before it opens any durable store or binds its listener. It SHALL hold the lock until the process exits, and SHALL never delete the lock file.

#### Scenario: A second agent on the same instance root
- **WHEN** an agent is running and a second agent starts with the same instance root
- **THEN** the second agent exits non-zero before serving, prints the decided stderr line naming the lock file, and writes nothing to the stores, while the first agent keeps serving unchanged

#### Scenario: A crashed agent leaves no stale lock
- **WHEN** an agent holding the lock is killed with SIGKILL
- **THEN** the next agent on that instance root starts normally
