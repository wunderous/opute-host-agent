# launcher-service Specification

## Purpose
Make a background agent outlive the session that started it, and come back after a reboot, by running it as a systemd user service.

## Requirements

### Requirement: A background start runs the agent as a systemd user service

When the npm launcher runs `start --background` and the user's systemd manager answers, it SHALL run the agent as
a user unit (owner decision D68). The unit is named for the launcher's runtime directory:
- `opute-host-agent.service` for the default directory;
- `opute-host-agent-<id>.service` for one set by `OPUTE_LOCAL_HOST_AGENT_RUNTIME_DIR`, where `<id>` is the first
  8 hex digits of the SHA-256 of its absolute path.

A launcher started with another runtime directory, such as a test's or a canary's, SHALL never change another
directory's unit.

The launcher SHALL write the unit to `$XDG_CONFIG_HOME/systemd/user/` (`~/.config/systemd/user/` when
`XDG_CONFIG_HOME` is unset), and the unit SHALL:
- begin with a marker line naming the launcher;
- run the binary that `start` resolved, with `--transport=http` and the same arguments;
- restart on failure;
- be wanted by `default.target`;
- append the agent's output to the launcher's `daemon.log`.

The launcher SHALL reload the user manager, enable the unit and start it, and print the MCP URL once the
instance it configured answers `/health`. It SHALL NOT write or remove a unit of that name that lacks its marker,
and SHALL refuse to start over one. When the service does not become healthy, the launcher SHALL disable and
stop it, remove its unit and its settings file, and exit 1 naming the log.

#### Scenario: Background start with a user manager
- **WHEN** a user with a systemd user session runs `start --background`
- **THEN** the unit is enabled and active, its main process is the agent, the agent no longer belongs to the cgroup of the process that ran the launcher, and the launcher prints the MCP URL

#### Scenario: A unit the launcher did not write
- **WHEN** the unit's file exists without the launcher's marker
- **THEN** `start --background` exits 1 naming the file, and changes nothing

#### Scenario: The service fails
- **WHEN** the agent exits before it answers `/health`
- **THEN** the unit is disabled, the unit and settings files are gone, and the launcher exits 1 naming `daemon.log`

### Requirement: The service keeps the agent's settings in a private file

The unit SHALL read the agent's environment from `$XDG_CONFIG_HOME/opute/launcher/agent.env` (`agent-<id>.env` for
a runtime directory set by `OPUTE_LOCAL_HOST_AGENT_RUNTIME_DIR`). The launcher SHALL
write that file with mode 0600 in a directory with mode 0700. It SHALL hold only the variables the launcher
passes to the agent whose names:
- start with `OPUTE_`, `HOST_`, `CLOUDFLARE_`, `TAILSCALE_` or `OLLAMA_`; or
- are `MCP_AUTH_TOKEN`, `PATH` or `TMPDIR`; or
- are `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY` or `ALL_PROXY`, in either case.

The `OPUTE_` variables SHALL already be filtered as the launcher filters them for any start. A value containing a
line break SHALL be refused before anything is written, naming the variable. The launcher SHALL NOT print the
file's contents.

#### Scenario: Settings survive a restart
- **WHEN** the service restarts or the host boots
- **THEN** the agent runs with the identity and token of the last background start, and with no variable outside the listed names

### Requirement: Starting again changes only what changed

A `start --background` while the service is active and its configured instance answers `/health` SHALL print the
URL and change nothing, if the unit and settings it would write equal those on disk. Otherwise it SHALL rewrite
them and restart the service.

#### Scenario: Unchanged start
- **WHEN** the same user runs `start --background` twice with the same settings
- **THEN** the second run prints the URL, and the agent's process is the same

#### Scenario: Upgrade
- **WHEN** a newer launcher runs `start --background` while an older launcher's service runs
- **THEN** the unit names the newer binary, and the service restarts on it with the same identity

### Requirement: An earlier launcher's daemon moves into the service

When the daemon state names a live process that an earlier start ran as a process, and the stored instance
answers `/health`, a `start --background` with a user manager SHALL stop that process, and then start the service.
When ownership cannot be proven, it SHALL refuse as before, and SHALL NOT signal the process.

#### Scenario: From 0.7.4
- **WHEN** a 0.7.4 launcher's background daemon runs, and the user runs `start --background` with this launcher
- **THEN** the old process exits, the service serves the same port, and `status` reports `mode` `service`

### Requirement: Lingering stays the user's choice

The launcher SHALL NOT enable or disable lingering. After a background start, when the user does not linger, it
SHALL say on stderr that the agent starts at login and stops when the user's last session ends, and name
`loginctl enable-linger`.

#### Scenario: A user who does not linger
- **WHEN** a background start runs for a user without lingering
- **THEN** stderr names `loginctl enable-linger`, and `status` reports `startsAtBoot` `false`

### Requirement: Without a user manager the launcher starts a process and says so

When the user's systemd manager does not answer, `start --background` SHALL start the agent as a detached
process, as before, and say on stderr that the agent stops when this session ends.

#### Scenario: No systemd user session
- **WHEN** `systemctl --user` fails, and the user runs `start --background`
- **THEN** the agent starts as a process, stderr says it stops with the session, and `status` reports `mode` `process`

### Requirement: Stop removes the service

`stop` SHALL disable and stop a service the launcher wrote, remove its unit and settings files, reload the user
manager, and clear the daemon state. For a daemon started as a process, `stop` SHALL behave as before.

#### Scenario: Stop
- **WHEN** the service runs, and the user runs `stop`
- **THEN** the listener closes, and the unit, the settings file and the daemon state are gone

### Requirement: Status names how the agent runs

The JSON that `status` prints SHALL include:
- `mode`: `service`, `process`, or `null` when no daemon runs;
- `startsAtBoot`: `true` only when the service is enabled and the user lingers.

A daemon is running when its service is active, or when its process is alive. The other fields and the exit code
SHALL be as before.

#### Scenario: A lingering user's service
- **WHEN** the service is active, and the user lingers
- **THEN** `status` reports `running` `true`, `mode` `service`, `startsAtBoot` `true`, and the service's main PID

### Requirement: A second agent keeps its instance apart

The launcher SHALL pass `OPUTE_HOST_AGENT_INSTANCE_ROOT` to the agent, in the foreground, as a process and in the
service's settings file, as it passes `OPUTE_STANDALONE_STATE_DIR` (owner decision D68, Q7). The published-package
canaries SHALL set it under their own temporary directory.

#### Scenario: A canary beside the user's agent
- **WHEN** the user's agent runs, and a canary starts another agent with its own runtime directory and instance root
- **THEN** the canary's agent takes its own instance lock and serves, and the user's agent and service are untouched
