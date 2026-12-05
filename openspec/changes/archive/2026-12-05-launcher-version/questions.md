# Owner questions

Each has a recommendation. On 2026-12-05 the owner answered the proposal for #81 with "Yes, implement, merge,
publish". The questions were decided as recommended, and recorded as D66.

### Q1. What `version` prints

- **A (recommended):** two plain lines, `@opute/host-agent <version>` and `host-agent <version>`. This is easy to
  paste into a bug report and to read, and `status` carries the same values as JSON for scripts.
- **B:** JSON, like `status`. This is harder to read in an issue, and duplicates what `status` now gives.

### Q2. Where the agent version comes from

- **A (recommended):** the binary's own `--version`, which it answers before it reads any setting. This is the
  binary that would run, including `OPUTE_HOST_AGENT_BINARY`. `status` reports what the binary said when the daemon
  was started, so it needs no download and no agent change.
- **B:** a new field in the agent's `/health`. That is an agent wire change for what the launcher can already know.

### Q3. `version` when the binary is not cached

- **A (recommended):** resolve it as `start` does, so it is downloaded and verified on first use. The answer is then
  the agent that `start` would run.
- **B:** print only cached versions. The agent line would then be missing exactly when a newcomer reports a
  first-run problem.
