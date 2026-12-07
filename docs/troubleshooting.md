# Troubleshooting

The common refusals, the message you see, and the command that fixes each. A
refused call changes nothing on the host, so you can fix the cause and ask
again.

The commands assume the [quickstart](../README.md#quickstart): the npm
launcher, started with `--background`. A tool's refusal reaches your assistant
as the tool result, so ask it to show you the error text if it only
paraphrases it.

When you report a problem, include the versions this prints (launcher 0.7.3
and later):

```bash
npx @opute/host-agent version
```

## The launcher won't start

### `OPUTE_REMOTE_AGENT_ID is required`

```text
OPUTE_REMOTE_AGENT_ID is required; set one explicit opaque canonical id before starting the Host Agent
```

The agent needs one identity of its own and never picks a default. Set it in
the shell you start the agent from:

```bash
export OPUTE_REMOTE_AGENT_ID="local-$(openssl rand -hex 8)"
```

Keep the same value across restarts: it names this host to every client.

### Port 3014 is already in use

```text
port 3014 already in use by another process; stop it or set HOST_MCP_PORT
```

Another process, often an agent you started earlier, holds the port. Check
for your own agent first:

```bash
npx @opute/host-agent status
npx @opute/host-agent stop
```

To run on another port instead, set `HOST_MCP_PORT` before starting, and use
the same port in your client's URL:

```bash
export HOST_MCP_PORT=3015
npx -y @opute/host-agent start --background
```

The release binary, started without the launcher, says
`listen tcp 127.0.0.1:3014: bind: address already in use` instead.

### `--allow-mutations needs a systemd user session`

```text
--allow-mutations needs a systemd user session: the agent runs changes in opute-workload.slice and refuses them until it exists. ...
```

The launcher creates `~/.config/systemd/user/opute-workload.slice` the first
time you allow changes, and that needs your user's systemd instance. A desktop
or SSH login has one; `su`, `sudo -u` and some containers don't. Start the
agent from a normal login. On a server where your user has no session while
logged out, keep its systemd instance running:

```bash
loginctl enable-linger "$USER"
```

The full message also prints the slice file, if you'd rather create it by
hand.

## The agent stops when you log out, or after a reboot

With launcher 0.7.5 and later, `start --background` runs the agent as the
systemd user service `opute-host-agent.service`. `status` says how it runs:

```bash
npx @opute/host-agent status
```

- **`"mode":"process"`.** The launcher found no systemd user session, so the
  agent belongs to the session that started it, and stderr said so at the
  start. Start it again from a desktop or SSH login.
- **`"startsAtBoot":false`.** Your user does not linger, so the service runs
  only while you are logged in. Keep it running without a login, and start it
  at boot:

  ```bash
  loginctl enable-linger "$USER"
  ```

- **The service fails to start.** Its output is in
  `~/.cache/opute/host-agent/standalone/daemon.log`, and
  `systemctl --user status opute-host-agent.service` shows its state.

### `... exists and this launcher did not write it`

Another unit named `opute-host-agent.service` is in
`~/.config/systemd/user/`. The launcher only rewrites a unit it wrote. Rename
or remove that unit, then start again.

## A change is refused

### `mutation refused: ... the bearer token is read-only on this agent`

```text
Error: mutation refused: create_vm has effect mutation; the bearer token is read-only on this agent. Start the agent with --allow-mutations, or use an OAuth client granted the mutate scope.
```

The agent starts read-only. Restart it with changes allowed:

```bash
npx @opute/host-agent stop
npx -y @opute/host-agent start --background --allow-mutations
```

An OAuth client is refused the same way, and the message names what it
holds. For example:

```text
OAuth client <id> holds the read scope. Grant it with OPUTE_OAUTH_CLIENTS=<id>:mutate and request a token with scope mutate.
```

Do what the message says: grant the client `mutate`, then request a new token
with that scope.

### `host_resource_enforcement_unknown`

```text
Error: host_resource_enforcement_unknown: class=normal pressure=normal reason=workload cgroup enforcement is not verified retryAfterMs=1000
```

Every change runs inside `opute-workload.slice`, under its resource limits,
and the agent refuses changes until it can verify that slice. VM launches say
`reason=Incus workload launch requires verified host cgroup enforcement`
instead. Check that the slice is loaded and has limits:

```bash
systemctl --user show opute-workload.slice -p MemoryHigh -p MemoryMax -p TasksMax
```

If systemd doesn't know it, start the agent with `--allow-mutations` through
the launcher from a login session, which creates it (see above). If a limit
shows `infinity`, the slice is one the launcher found and kept: add the
launcher's limits to its `[Slice]` section, then reload systemd:

```ini
[Slice]
MemoryHigh=10G
MemoryMax=11G
MemorySwapMax=1G
CPUQuota=600%
CPUWeight=100
TasksMax=4096
```

```bash
systemctl --user edit --full opute-workload.slice
systemctl --user daemon-reload
```

If the slice has its limits, restart the agent from that login session, so the agent runs inside
your user's systemd instance:

```bash
npx @opute/host-agent stop
npx -y @opute/host-agent start --background --allow-mutations
```

## VM and cluster tools fail

### `virtualization_stack_absent`

```text
Error: virtualization_stack_absent: the incus virtualization stack is not installed on this host; install it with install_virtualization_stack, or run `npx @opute/host-agent setup` in a terminal
```

VM and cluster tools need Incus. Run, as yourself, in a terminal:

```bash
npx -y @opute/host-agent setup
```

`sudo` asks for your password once; `setup` installs Incus, whose package
carries the QEMU its VMs run on, and podman, adds you to `incus-admin`, and restarts the agent. If you have
passwordless sudo, or the agent runs as root, the
`install_virtualization_stack` tool installs Incus too.

### `... is not in incus-admin`

```text
alice is not in incus-admin: run `npx @opute/host-agent setup` in a terminal, which installs Incus and adds alice with your password
```

or, when you are in the group but the agent started before you were:

```text
alice is in incus-admin, but this agent started before that: run `npx @opute/host-agent setup` in a terminal, which gives the running agent access
```

A running process keeps the groups it started with, and since the agent runs
as a user service, logging out and back in doesn't give it new ones: its user
manager keeps the groups it had at boot. `setup` gives the running agent access
to Incus's socket at once, and restarts it:

```bash
npx -y @opute/host-agent setup
```

That access lasts until Incus next restarts or the host reboots; by then a new
login has the group. If Incus restarts first, the agent's error names `setup`
again, and running it again restores access.

### `sudo: a password is required`

```text
... sudo: a password is required; run `npx @opute/host-agent setup` in a terminal, which installs this with your password; the agent needs no root after it
```

On Ubuntu 26.04, whose default sudo is sudo-rs, the refusal reads
`sudo: interactive authentication is required` instead. The agent installs
packages with `sudo -n`, which never asks for a password, so it is refused
unless you have passwordless sudo. Don't add a sudoers rule for
the agent: run `npx -y @opute/host-agent setup` in a terminal, which installs
Incus and podman with your password once.

## Provider tools are missing

The K3s, Cloudflare and Tailscale tools come from provider plugins, which run
as their own services. If one isn't running when the agent starts, the
agent's log shows:

```text
level=WARN msg="provider generation restore pending; retrying until the provider answers" provider_id=... stage=provider_connect ...
```

From 0.7.1 the agent keeps retrying and publishes the provider's tools as
soon as it answers, logging `provider generation restored`. Start the
provider's service; you don't need to restart the agent. Agents before 0.7.1
try once, so restart the agent after the provider is up.

A restore that fails for another reason is logged as
`provider generation restore skipped` with its stage and error, and isn't
retried.
