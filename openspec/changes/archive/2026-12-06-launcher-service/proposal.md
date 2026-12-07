# The launcher runs a background agent as a systemd user service

Status: **accepted (owner, 2026-12-05) as D68**: "yes go ahead with your proposals", with the service as the
default for `start --background` and the agent's token kept on disk at mode 0600 ([Q1, Q2](questions.md)); Q3–Q7
as recommended. Target 0.7.5, launcher only.

## Why

`npx @opute/host-agent start --background` spawns the agent as a detached child process. The child stays in the
cgroup of whatever started it: a terminal, an SSH login, an assistant's app. When that ends, or the host
reboots, the agent stops, and nothing starts it again. Found in m51 when the agent was installed natively for
opute.io: started from the Claude app, the agent ran inside the app's scope
(`app-com.anthropic.Claude-….scope`) and would stop when the app quit. A host that serves sites needs an agent that
outlives the session that started it and comes back after a reboot.

## What Changes

- **The service.** With a systemd user session, `start --background` writes the user unit
  `opute-host-agent.service`, enables it and (re)starts it. The unit:
  - runs the binary `start` resolved, with the same arguments, under `Restart=on-failure`;
  - is `WantedBy=default.target`, so the user manager starts it at login, or at boot when the user lingers;
  - appends the agent's output to the existing `daemon.log`;
  - carries a first-line marker. The launcher only rewrites or removes a unit with that marker, and refuses to
    start over a same-named unit it did not write;
  - is named for the launcher's runtime directory: `opute-host-agent.service` by default, and
    `opute-host-agent-<id>.service` when `OPUTE_LOCAL_HOST_AGENT_RUNTIME_DIR` sets another directory. So a test or
    the published-package canary never touches the user's own agent ([Q6](questions.md)).
- **The settings file.** The unit's `EnvironmentFile` is `$XDG_CONFIG_HOME/opute/launcher/agent.env`, mode 0600 in
  a 0700 directory. It holds the agent's identity, its token and its other settings, so restarts and boots reuse
  them ([Q2](questions.md), [Q3](questions.md)).
- **Starting again.** A `start --background` whose unit and settings are unchanged, with the service healthy,
  prints the URL and changes nothing. Otherwise it rewrites both and restarts the service. This is also how a
  newer launcher upgrades the agent.
- **Moving an earlier daemon.** A daemon that an earlier launcher started as a process, and that this launcher
  proves it owns, is stopped and replaced by the service ([Q5](questions.md)).
- **Boot.** The launcher never enables lingering. When the user does not linger, it says on stderr that the
  agent starts at login and stops at logout, and names `loginctl enable-linger` ([Q4](questions.md)).
- **No user session.** In a container or a WSL distribution without systemd, `start --background` starts a
  process as before, and says on stderr that the agent stops when this session ends.
- **A second agent's lock.** The launcher passes `OPUTE_HOST_AGENT_INSTANCE_ROOT` to the agent, and the
  published-package canaries set it, so a canary's agent never collides with the user's agent over the instance
  lock ([Q7](questions.md)).
- **`stop`** disables and stops the service, removes the unit and the settings file, and reloads the user manager.
- **`status`** gains:
  - `mode`: `service`, `process`, or `null` when nothing runs;
  - `startsAtBoot`: `true` only for an enabled service of a lingering user.
- **Docs.** `help`, the npm README, the root README and `docs/troubleshooting.md` describe the service and
  lingering.

## Impact

- **Not changed:**
  - the agent binary;
  - foreground `start`, `url` and `version`;
  - the workload slice (D56);
  - the existing `status` fields and exit code.
- **New on the host:** `~/.config/systemd/user/opute-host-agent.service` and `~/.config/opute/launcher/agent.env`.
  The token was already in the agent's environment; it is now also on disk at mode 0600, readable only by the
  user.
- **Rollback:**
  1. Run `stop` with 0.7.5, which removes both files.
  2. Start with 0.7.4 as before.

  0.7.4's launcher knows nothing of the unit. Run on a host where the service still runs, it would refuse the
  busy port.
