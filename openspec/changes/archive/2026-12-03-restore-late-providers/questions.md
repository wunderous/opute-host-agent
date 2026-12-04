# Owner questions

Each has a recommendation. The owner chose "the provider reconnect fix as m48" on 2026-12-03, and the questions were
decided as recommended, recorded as D64.

### Q1. How long to retry

- **A (recommended):** until the provider answers, the generation stops being active, or the agent stops. Waits
  double from 1 s to 30 s, so a provider that never starts costs one connection attempt every 30 s.
- **B:** give up after a fixed number of attempts. A provider that starts after that is lost again until the agent
  restarts, which is the defect.

### Q2. Which failures to retry

- **A (recommended):** only a provider that is not answering yet: the connection or the install-manifest call fails.
  Every other stage fails the same way on every attempt, so it is logged once and skipped, as before.
- **B:** retry every failure. That repeats a descriptor or identity error every 30 s for the life of the agent.

### Q3. Reporting a pending restore

- **A (recommended):** the agent's log only: a warning when the restore is first pending, and a line when it
  succeeds. The provider's tools appear in `tools/list` once it is restored.
- **B:** also add a field to a tool's output. That is a new user-visible contract for a transient state.

### Q4. Activation during a late restore

- **A (recommended):** activation and a late restore take one lock, and a late restore first checks that its
  generation is still its provider's active one and is not mounted. Activations already run one at a time in practice.
- **B:** no lock. A late restore could then mount a generation an activation has just replaced.
