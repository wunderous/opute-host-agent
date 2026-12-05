# The launcher reports its version and the agent's

Status: **accepted (owner, 2026-12-05) as D66**: "Yes, implement, merge, publish" for
[wunderous/opute-host-agent#81](https://github.com/wunderous/opute-host-agent/issues/81), with
[Q1–Q3](questions.md) as recommended. Target 0.7.3, launcher only. Published as `0.7.3` (launcher only) on 2026-12-05.

## Why

There is no way to ask the npm launcher which version it runs. `npx @opute/host-agent --version` is taken as
`start --version`. The launcher then refuses with `OPUTE_REMOTE_AGENT_ID is required`, or, with an identity set,
downloads the agent and passes the flag to it. `status` names no version at all. A bug report has to guess both the
launcher's version and the agent's, and since a launcher-only release (such as 0.5.1) runs an earlier agent, the two
can differ.

## What Changes

- **`version` and `--version`.** The launcher prints two lines on stdout and exits 0:
  ```text
  @opute/host-agent <launcher version>
  host-agent <agent version>
  ```
  - The agent version is what the agent binary prints for `--version`. The binary is resolved as `start` resolves
    it: `OPUTE_HOST_AGENT_BINARY`, or the release binary for this launcher, downloaded and verified if it is not
    cached yet.
  - Nothing is started. No agent identity is needed, and no listener, daemon state or slice is touched.
  - When the binary cannot be resolved or does not answer, the launcher line is still printed. Then the launcher
    exits 1 with `host-agent version unavailable` on stderr.
- **`status`.** Its JSON gains:
  - `launcherVersion`, always;
  - `agentVersion`, the version the agent binary reported when this launcher started it in the background. It is
    `null` when no daemon runs, or the daemon was started by an earlier launcher.
- `--version` anywhere other than first is unchanged: `start --version` still passes it to the agent.
- `help` lists the command, and the npm README's command table names it and the new `status` fields.
- [`docs/troubleshooting.md`](../../../../docs/troubleshooting.md) asks for the output of `version` in bug reports.

## Impact

- **Not changed:**
  - the agent binary;
  - `start`, `stop` and `url`;
  - the `status` fields that were already there, and its exit code.

  0.7.3 republishes the 0.7.2 release files under a 0.7.3 pin; only the npm package changes. So `version` on 0.7.3
  prints `host-agent 0.7.2`.
- **New on the host:** the daemon state file `daemon.json` records `agentVersion` at a background start.
- **Rollback:** 0.7.2's launcher ignores the extra field, so a rollback needs no cleanup.
