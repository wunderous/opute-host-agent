# One `setup` command prepares a host, with the user's own password

Status: **accepted (owner, 2026-12-06) as D69**: "Don't use the temporary sudoers grant. Fix the root cause in the
product … Treat this message as my go-ahead to implement and publish." Q1–Q8 decided as recommended, under the
owner's standing rule to decide judgement calls and report them. Q2 departs from the owner's sketch, with the
evidence below. Target 0.8.0 (agent and launcher).

## Why

- **Passwordless sudo.** `install_virtualization_stack` and `ensure_oci_builder` install packages with `sudo -n`.
  A real user has sudo with a password, not passwordless sudo, so both are refused. The only way through was a
  sudoers drop-in, which is the standing root grant a user should never have to write for an agent.
- **The group.** Since D68, a lingering user's agent runs under their user manager (`systemd --user`). Every
  service the manager starts gets the manager's groups, which the manager took once, at boot. So when
  `install_virtualization_stack` adds the user to `incus-admin`:
  - "Log out and back in", as the README says, does not restart a lingering manager, so the agent never gets the
    group until a reboot.
  - Restarting the agent's service does not help either: it inherits the manager's old groups.
  - Restarting the manager itself (`user@<uid>.service`) would end a desktop user's graphical session.
  - An unprivileged process cannot take a group it lacks. Ubuntu 26.04 ships no `sg` or `newgrp`, and `setpriv`
    needs root.

## What Changes

- **`host-agent setup --user <name>`** is a new agent command that runs as root (with `sudo`). It does what
  `install_virtualization_stack` and `ensure_oci_builder` do, with the same code:
  - installs Incus from the pinned Zabbly repository, whose package carries the QEMU that Incus VMs run on;
  - adds `<name>` to `incus-admin`;
  - installs the default image builder (podman).

  Then it grants `<name>` access to the running Incus socket by a POSIX ACL entry
  ([Q2](questions.md)), so an agent that started before the membership can use Incus at once. The entry lives
  only on the live socket: the next socket Incus creates (a reboot, an Incus restart) has none, and by then a new
  login has the group. It prints what it did as JSON, changes nothing that is already in place, and refuses to
  run without root.
- **`npx @opute/host-agent setup`** is a new launcher command, run in the user's terminal as the user:
  - It resolves the agent binary as `start` does, and runs `sudo <binary> setup --user <user>`. `sudo` asks for
    the user's password once; the launcher never sees it.
  - Then it restarts the launcher's agent service, if one runs, and waits until the agent answers.
  - It writes no sudoers file and no other standing grant, and needs no agent identity. After it, the agent
    needs no root for VMs, clusters or images.
- **Root without sudo.** An agent that runs as root installs packages directly, not through `sudo -n`.
- **Refusals name the remedy.** `npx @opute/host-agent setup` is named when:
  - a package step is refused because `sudo -n` needs a password ([Q5](questions.md));
  - the Incus socket is refused, whether or not the user is already in `incus-admin`;
  - Incus is not installed (`virtualization_stack_absent`).
- **Docs.** The README quickstart and `docs/troubleshooting.md` move to `setup`, as do the site's install and
  troubleshooting pages and the npm README.

## Impact

- **Not changed:**
  - the MCP tools, their schemas and catalog, and the D68 service;
  - `install_virtualization_stack` itself, which still works for a user with passwordless sudo or an agent run as
    root;
  - every other use of `sudo -n` (system-scope services, lingering).
- **New on the host:** the packages, the `incus-admin` membership, and an ACL entry on the live Incus socket. That
  entry grants what the membership already grants, and lapses with the socket.
- **Rollback:** 0.7.5's launcher and 0.7.4's agent ignore everything `setup` did, except that Incus and podman stay
  installed and the user stays in `incus-admin`, as after `install_virtualization_stack`.
