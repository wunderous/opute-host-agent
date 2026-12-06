# Owner questions

Each has a recommendation. On 2026-12-05 the owner chose the service as the default and the token on disk (Q1 A,
Q2 A), and answered the proposal with "yes go ahead with your proposals". Q3–Q7 are decided as recommended, under
the owner's standing rule to decide judgement calls and report them. Recorded as D68.

### Q1. Is the service the default for `start --background`?

- **A (recommended, owner):** yes, whenever a systemd user session exists. "Background" means "keeps running"
  to a user. A process that dies with the terminal surprises them, and a host that serves anything needs the
  service.
- **B:** an opt-in flag such as `--service`. Every user who needs it would have to discover it first, and the
  README's quickstart would keep starting an agent that dies at logout.

### Q2. May the launcher keep the token on disk?

- **A (recommended, owner):** yes, in a 0600 file in a 0700 directory, which the unit names in `EnvironmentFile`.
  A service that restarts or boots on its own needs its identity and token without a shell. They live in the
  launcher's own directory, so a user's other files are untouched.
- **B:** no. The service would then need the user to put the token somewhere systemd can read it, which is the
  same file with more steps.

### Q3. What goes in the settings file?

- **A (recommended):** the agent's settings, not the whole shell:
  - every variable the launcher passes today whose name starts with `OPUTE_` (after its existing filtering),
    `HOST_`, `CLOUDFLARE_`, `TAILSCALE_` or `OLLAMA_`;
  - `MCP_AUTH_TOKEN`, `PATH` and `TMPDIR`;
  - the proxy variables (`HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY`, `ALL_PROXY`, each in either case).

  Those are the names the agent reads. Session variables such as `HOME`, `XDG_RUNTIME_DIR` and
  `DBUS_SESSION_BUS_ADDRESS` come from the user manager, which sets them correctly at boot. A value with a line
  break is refused, naming the variable.
- **B:** the whole environment. It would persist unrelated secrets from the user's shell, and stale session
  values that are wrong after a reboot.

### Q4. Does the launcher enable lingering?

- **A (recommended):** no. It says on stderr when the user does not linger, names `loginctl enable-linger`, and
  `status` reports `startsAtBoot`. Lingering keeps every one of the user's services running without a login. That
  is the user's call, and some systems require an administrator for it.
- **B:** yes, on every background start. That changes a login policy as a side effect of starting a program.

### Q5. What happens to a daemon an earlier launcher started?

- **A (recommended):** a background start that proves it owns the daemon (the stored instance answers `/health`)
  stops it and starts the service. This is the upgrade path from 0.7.4 and earlier, and needs no manual `stop`.
- **B:** refuse until the user runs `stop`. That adds a step to every upgrade and gains nothing, since ownership
  is proven either way.

### Q6. One service per user, or one per runtime directory?

- **A (recommended):** one per runtime directory. `opute-host-agent.service` belongs to the default directory, and
  a directory set by `OPUTE_LOCAL_HOST_AGENT_RUNTIME_DIR` gets `opute-host-agent-<id>.service` and
  `agent-<id>.env`, with `<id>` taken from its path. The launcher already tells daemons apart by runtime directory
  (`daemon.json`). The published-package canary sets its own directory and runs with the user's session, so it
  would otherwise take over, and then remove, the service of the user's real agent, for example under
  `make check-site` on a maintainer's host.
- **B:** one fixed name. It is simpler, but a canary or test would replace the user's own agent.

### Q7. How does a second agent, such as the canary, keep its instance lock apart?

Found running the local read-only canary on a host where the user's own agent runs: the canary's agent refused to
start, because its instance lock (`~/.config/opute/instances/standalone/host-agent.lock`) was the user agent's. The
launcher passed the canary's `OPUTE_STANDALONE_STATE_DIR`, but it strips `OPUTE_HOST_AGENT_INSTANCE_ROOT`, and the
lock lives in the instance root. 0.7.4's canary fails the same way on such a host, so this predates D68. D68 makes a
long-running agent on a maintainer's host the normal case, though, so it is fixed with it.

- **A (recommended):** the launcher passes `OPUTE_HOST_AGENT_INSTANCE_ROOT` to the agent, as it already passes
  `OPUTE_STANDALONE_STATE_DIR`, and both published-package canaries set it under their own temporary directory. It
  names a directory, not a credential, so passing it grants nothing.
- **B:** the canary stops the user's agent while it runs. That interrupts a host that serves.
