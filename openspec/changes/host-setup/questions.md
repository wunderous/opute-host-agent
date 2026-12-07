# Owner questions

Each has a recommendation. On 2026-12-06 the owner set the goal and gave the go-ahead to implement and publish.
Every question here is decided as recommended under the owner's standing rule to decide judgement calls and
report them. Recorded as D69.

### Q1. Where do the privileged steps run?

- **A (recommended):** in the agent binary, as `host-agent setup --user <name>` run with `sudo`. It calls the same
  `install_incus_stack` and image-builder code as the tools, so there is one implementation of how Incus is
  installed: one pinned repository, version check and container defaults. The launcher only resolves the binary
  and runs `sudo` in the user's terminal.
- **B:** a script in the launcher. That would be a second copy of the install that drifts from the tools, and
  users of the binary without npm would not get it.

### Q2. How does an agent that is already running get access to Incus?

The owner's sketch: restart the user service, so the agent gets the new group. Measured on Ubuntu 26.04 (this
workstation and the dev VM), that cannot work:
- a user service takes the user manager's groups, which the manager took at boot, and a lingering manager
  outlives logouts;
- an unprivileged process cannot add a group: there is no `sg` or `newgrp`, and `setpriv` needs `CAP_SETGID`;
- restarting `user@<uid>.service` would end a desktop user's graphical session.

The options:
- **A (recommended):** `setup`, as root, adds an ACL entry for the user to the live Incus socket
  (`/var/lib/incus/unix.socket`, `srw-rw---- root:incus-admin`). On the dev VM a user outside `incus-admin` was
  refused, then launched and listed a container with the entry, then was refused again once it was removed. The
  entry grants exactly what `incus-admin` grants, to that user only. It lives on the live socket, not in any
  configuration, so it lapses when Incus next creates its socket, at a reboot or an Incus restart; by then the
  user manager has the group. If Incus restarts before that, the refusal names `setup` again, and rerunning it
  restores the entry. The agent's service is still restarted, so it re-reads the host it now manages.
- **B:** restart the user manager. It is clean on a server, but ends a desktop session.
- **C:** a system unit with `User=` for the agent, which gets fresh groups at every start. That redesigns D68, and
  every later restart or upgrade would need root.
- **D:** restart only the service, as sketched. The agent would still lack the group.

### Q3. What does `setup` install?

- **A (recommended):** what the tools install by default:
  - Incus from the Zabbly stable channel at the pinned version (`install_virtualization_stack`'s defaults);
  - not the archive's `qemu-system-x86` (`installQemu` stays false, as in the tool): Zabbly's `incus` package
    carries its own QEMU (`/opt/incus/bin/qemu-system-x86_64`, measured on the dev VM), which is what Incus VMs
    run on, and the archive package would be x86-only;
  - the default image builder, podman (`ensure_oci_builder` with `auto`).

  Nothing else: no K3s, no providers, no network changes beyond Incus's own bridge.
- **B:** Incus only. Then building images would still need a privileged step later.

### Q4. Which version?

- **A (recommended):** 0.8.0 for both the agent and the launcher. It adds a command to each, and the refusals
  change text. That is a minor release; D68's launcher-only fix was a patch.
- **B:** 0.7.6.

### Q5. Which refusals name `setup`?

- **A (recommended):**
  - the package steps (`sudo -n apt-get`, `dpkg`, `install`, `rm`, `usermod`, `systemctl`, as
    `install_virtualization_stack`, `ensure_oci_builder` and host-tool installs run them) when sudo wants a
    password or the user may not use it;
  - the Incus socket refusal;
  - `virtualization_stack_absent`.

  These are exactly the cases `setup` fixes. Other `sudo -n` uses (system-scope services, lingering) are outside
  what `setup` does, and are unchanged.
- **B:** every `sudo -n` refusal. Then `setup` would be named for problems it does not fix.

### Q6. Who may run the launcher's `setup`?

- **A (recommended):** the user who runs the agent, from their own terminal. Run as root (for example with
  `sudo npx …`), it refuses and says to run it as yourself, because it needs to know which user to add and which
  user service to restart. The agent's `setup` takes the user explicitly and refuses `root`.
- **B:** accept root and use `SUDO_USER`. That is easy to get wrong when there is no `SUDO_USER`, and restarting
  another user's service from root needs that user's manager.

### Q7. What does a rerun do?

- **A (recommended):** the same steps. Each one is a no-op when it is already in place: apt keeps the installed
  version, `usermod -aG` keeps the membership, the ACL entry is set again, and the image builder is found. So a
  rerun is always safe, and is the remedy the refusals name.
- **B:** skip everything when Incus is found. That would not restore a lapsed ACL entry.

### Q8. What about a process agent, with no user manager?

- **A (recommended):** `setup` restarts the service when the launcher runs one. A process agent (D68's fallback)
  gets the socket entry like a service does, so it can use Incus without a restart. `setup` says so, and names
  `start --background` for picking up anything else.
- **B:** restart a process agent too. That needs its identity and token, which `setup` deliberately does not
  take.
