# D68: the launcher runs a background agent as a systemd user service

On 2026-12-05 the Host Agent was installed natively on the owner's workstation for opute.io, with the README's
`npx @opute/host-agent start --background --allow-mutations`. The agent then ran inside the cgroup of the app that
started it (`app-com.anthropic.Claude-….scope`): quitting that app, logging out, or rebooting would stop it, and
nothing would start it again. The owner accepted the fix as D68 ("yes go ahead with your proposals"):
[`launcher-service`](../../openspec/changes/archive/2026-12-06-launcher-service/proposal.md).

## What changed (launcher 0.7.5, in wunderous/host-agents)

- **The service.** With a systemd user session, `start --background` writes `opute-host-agent.service` and
  `~/.config/opute/launcher/agent.env` (0600, in a 0700 directory), then enables and starts the service.
- **Starting again.** A start with unchanged settings changes nothing; changed settings, or a newer launcher,
  restart the service.
- **Moving an earlier daemon.** An owned daemon an earlier launcher started as a process moves into the service.
- **Lingering.** The launcher never enables it; it names `loginctl enable-linger` when the user does not linger.
- **No user session.** Without one, the launcher falls back to a process and says so.
- **`stop` and `status`.** `stop` removes both files. `status` adds `mode` and `startsAtBoot`.
- **Q6.** Each runtime directory gets its own unit, so a test or the published-package canary, which set
  `OPUTE_LOCAL_HOST_AGENT_RUNTIME_DIR`, never touches the user's own agent.

The agent binary is unchanged: 0.7.5 pins v0.7.4's release files.

## Evidence

- **Tests first.** [`before-d68.log`](before-d68.log) is the launcher test suite with the new tests, run against
  0.7.4's launcher: 7 of 28 fail, each because 0.7.4 starts a process, with no unit, settings file or message.
  - The tests run against a fake user manager: a `systemctl` that runs the unit's `ExecStart` with its
    `EnvironmentFile`, and a `loginctl` for `Linger`.
  - Every process-mode test pins the fallback, so no test reaches the real user manager.
  - With 0.7.5's launcher, every test passes (27; the Windows test is skipped on Linux).
- **Failing first: run `m52-before`.** Journey `m52.service` with the published 0.7.4 launcher as the launcher under
  test, on a draft of the journey:
  - the agent stayed in the newcomer's `session-32.scope`;
  - it held that session open after logout ("2 closing");
  - it was gone after the reboot (`ConnectionRefused`);
  - `stop` found nothing to remove.

  The draft's other failures were the journey's own:
  - a `loginctl show-user -p State,Linger` that printed nothing;
  - allowances for session units the reboot clears;
  - the undeclared `linger` state key.
- **Gate `e2e-launcher-service`, run `m52-r4`.** The packed 0.7.5 launcher of host-agents `fef120d` (the tarball that
  ships, sha256 `4f651e39…`), with the v0.7.4 release binary, as a newcomer on the dev VM, ran in 101 s of steps:
  - the 0.7.4 daemon moved into `opute-host-agent.service` under `user@1002.service`;
  - the settings file is 0600 with the token and no `HOME`;
  - `status` said `service`, and `startsAtBoot` turned true once the newcomer lingered;
  - with every login ended, the user was `lingering` and the agent answered with its identity;
  - after a reboot (a new boot id), before any login, the service served again with the same identity;
  - `stop` closed the listener and removed both files.

  Three earlier candidate runs are retired to `.parity/retired/m52`:
  - `m52-r3` passed on the launcher before Q7. Q7 changed the launcher, so the gate was rerun on the shipping
    tarball.
  - `m52-r1` and `m52-r2` passed every launcher assertion and failed on the journey's own steps:
    - `m52-r1`: a `get_host_info` call with no `tools/list` before it;
    - `m52-r1` and `m52-r2`: a logout that left the held login's `sleep` in a closing session. `loginctl
      terminate-session` does nothing to a closing session, so the journey now stops the session's scope.
- **Real systemd on the owner's workstation.** `make check-site` in host-agents passes beside the owner's
  running native agent. Its read-only canary started the packed 0.7.5 launcher through the real user manager, in
  a unit of its own (Q6) and with its own instance root (Q7), and `stop` removed that unit. Before Q7 the canary's
  agent refused to start on the shared instance lock, and 0.7.4's canary fails the same way there.
- **Published.** On 2026-12-06:
  - host-agents#72 (merge `7fad030`), tag `v0.7.5`, Publish run 47683128408 (read-only canary passed first time);
  - npm `latest` 0.7.5, and MCP Registry run 47683494256;
  - the site promoted in host-agents#73 (`9f3ace7`) and deployed to the site VM; the install page names the service.

  From npm, `npx -y @opute/host-agent@0.7.5 start --background --allow-mutations` moved the owner's native agent from
  a process in the Claude app's scope into `opute-host-agent.service`, under `user@1000.service`. It answered
  `get_host_info` with the same identity, and `status` reports `startsAtBoot` true.
- **Harness.** A `reboot` step kind (`devvm.reboot`: reboot from inside, wait for a new boot id, settle as a boot
  does), with a format test.
