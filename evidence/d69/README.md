# D69: one `setup` command prepares a host with the user's own password

The native agent on the owner's workstation (D68) could not install Incus. `install_virtualization_stack` and
`ensure_oci_builder` run packages through `sudo -n`, which a user whose sudo asks for a password is refused, and the
only way through was a sudoers drop-in. Since D68 a lingering user's agent also never gets a new group from a
login, so the README's "log out and back in" no longer worked. The owner rejected the drop-in and asked for the
root cause to be fixed in the product: [`host-setup`](../../openspec/changes/host-setup/proposal.md).

## What changed (0.8.0)

- **Agent: `host-agent setup --user NAME`**, run as root. It does three things with the tools' own code:
  - installs Incus as `install_virtualization_stack` does by default (Zabbly's package carries the QEMU its VMs
    run on, so the archive's `qemu-system-x86` stays out, Q3) and adds NAME to `incus-admin`;
  - installs podman as `ensure_oci_builder` with `auto` does;
  - adds a POSIX ACL entry for NAME to the live Incus socket (Q2).

  It prints JSON, refuses without root, without `--user`, or for `root`, and is safe to rerun.
- **Agent: root without sudo.** An agent run as root installs packages directly.
- **Agent: refusals name the remedy (Q5).** These name `npx @opute/host-agent setup`:
  - a package step that `sudo -n` refuses, in classic sudo's wording or in sudo-rs's (Ubuntu 26.04's default);
  - the Incus socket refusal;
  - `virtualization_stack_absent`.
- **Launcher: `npx @opute/host-agent setup`**, in wunderous/host-agents. It refuses to run as root, then runs
  `sudo <binary> setup --user $USER` on the user's terminal, without the agent's identity or token. After that it
  restarts the launcher's own service and waits for health. It exits with sudo's code and writes no file of its own.
- **Docs.** README step 5, `docs/troubleshooting.md`, the npm README, and the site's install and troubleshooting
  pages.

## Why an ACL entry, not a restart (Q2)

On Ubuntu 26.04 (the workstation and the dev VM), a user service takes its groups from the user manager, which
takes them once, at boot. A lingering manager outlives every logout. An unprivileged process cannot take a group:
there is no `sg` or `newgrp`, and `setpriv` needs `CAP_SETGID`. Restarting `user@UID.service` would end a desktop
session. On the dev VM, a user outside `incus-admin` was refused by the socket, used Incus once root added the
entry, and was refused again once it was removed. The entry lives only on the socket Incus created, so it lapses
when Incus restarts or the host reboots, and by then the manager has the group.

## Evidence

- **Tests first.**
  - [`before-d69-agent.log`](before-d69-agent.log): the agent's new tests fail on the 0.7.4 code.
  - [`before-d69-launcher.log`](before-d69-launcher.log): the 4 launcher `setup` tests fail on 0.7.5's
    `index.js`.
  - The ACL encoding test (`socket_acl_with_user`, the bytes `setfacl -m u:UID:rw` writes for a 0660 socket) has no
    0.7.4 counterpart to fail on; the journey's `acl` step reads the entry back from the kernel.
  - Agent: 477 unit tests pass, with `rust-check`, the suites and the fuzz targets. Launcher: 31 pass. The root refusal runs under `unshare -r`.
- **Failing first: run `m53-before`.** Journey `m53.setup` with the published 0.7.5 launcher and the v0.7.4
  binary, on a draft of the journey:
  - `install_virtualization_stack` and `ensure_oci_builder` were refused by `sudo -n` with no remedy;
  - the socket refusal said to run `install_virtualization_stack` or `usermod`, then log in again;
  - `setup` printed the usage and exited 1, so the newcomer never got Incus access, and every VM step failed.

  The draft's other failures were the journey's own (an unconfirmed `builder` step, the held login's processes).
  The run's opening restore also differed from the baseline by Ubuntu's release-upgrade stamp alone, which the
  login banner rewrites once the snapshot's daily stamp is stale; restores now ignore that file (`devvm.py`
  `RESTORE_VOLATILE`, with a harness test).
- **Gate `e2e-setup`, run `m53-r3`.** It used candidate `rust-0.8.0-rc1` (commit `901cc3ab2`) and the packed 0.8.0
  launcher of host-agents `150e8b0` (the tarball that ships). The newcomer is in the `sudo` group, with sudo that
  asks for a password, and lingers. Their service agent was refused with the remedy:
  - `sudo: a password is required; run `npx @opute/host-agent setup` in a terminal, …`, for both package tools;
  - `newcomer is not in incus-admin: run `npx @opute/host-agent setup` in a terminal, …`, for `create_vm`.

  `setup` in a pty took 83 s, and sudo prompted once. It printed the JSON and `restarted opute-host-agent.service`.
  It moved the VM's Incus from 7.5.1 to 7.7 (Zabbly stable, within the pinned major, as the tool does) and
  installed podman. Afterwards:
  - the boot id and the held login were unchanged;
  - the socket ACL held `user:1002:rw`;
  - the restarted agent's process still lacked `incus-admin`, yet `create_vm` made `sandbox` RUNNING, and
    `delete_vm` removed it;
  - `ensure_oci_builder` found podman;
  - `sudo -n` was still refused, and the sudoers files hashed the same;
  - a rerun of `setup` passed in 7 s, with one entry on the socket.

  `m53-r1` and `m53-r2` passed every product assertion. They failed on the journey's own declarations: a guessed
  result field, the cached VM image volume, the overlay module, and podman's pause scope; then two persist
  entries that the corrected cleanup no longer needed. They are retired to `.parity/retired/m53`.
