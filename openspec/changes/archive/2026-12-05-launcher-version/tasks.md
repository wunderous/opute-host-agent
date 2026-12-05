## 1. Decision

- [x] 1.1 Decide (owner, 2026-12-05): D66, `version` and `--version` print the launcher and agent versions, and `status` names both; Q1–Q3 as recommended; target 0.7.3, launcher only.

## 2. Tests first

- [x] 2.1 Launcher tests in wunderous/host-agents `npm/local-host-agent/index.test.js` that fail against 0.7.2's launcher: `version` and `--version` print both versions with no agent identity and do not start the agent; a missing binary prints the launcher line and exits 1; `status` names both versions for a running daemon and the launcher's alone when none runs. All five fail before the change (`evidence/d66/before-d66.log`).

## 3. Launcher

- [x] 3.1 `npm/local-host-agent/index.js`: the `version` command, `--version` as the first argument, `agentVersion` in the daemon state at a background start, and both versions in `status`; `help` and the npm README name them.
- [x] 3.2 `docs/troubleshooting.md` asks for the output of `version` in bug reports.

## 4. Evidence and release

- [x] 4.1 The packed 0.7.3 launcher, as a fresh user with a private HOME and the 0.7.2 release binary: `version` and `--version` with no identity; a background start, then `status` with both versions; a missing binary exits 1. `evidence/d66/packed-launcher.txt`.
- [x] 4.2 Release 0.7.3: the host-agents pin `release/v0.7.3.json` names opute-host-agent `v0.7.2`'s files unchanged; tag, Publish, read-only canary, npm `latest`, MCP Registry; the published package passes `version` from npm. Published 2026-12-05: host-agents#68 (merge `755acf3`), tag `v0.7.3`, Publish run 47513668966 (read-only canary passed first time), npm `latest` 0.7.3, MCP Registry; the site was promoted in host-agents#69; `npx -y @opute/host-agent@0.7.3 version` from npm prints `0.7.3` and `0.7.2` (`evidence/d66/published.txt`).
