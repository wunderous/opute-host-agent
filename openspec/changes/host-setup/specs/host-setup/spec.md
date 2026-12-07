## ADDED Requirements

### Requirement: The agent's setup command prepares the host as root

`host-agent setup --user <name>` SHALL run only as root, and SHALL refuse, changing nothing, without root, without
`--user`, or for the user `root` (owner decision D69). It SHALL, with the code of the tools that do each step:
1. install the Incus stack as `install_virtualization_stack` does by default, from the pinned repository and
   version;
2. add `<name>` to `incus-admin`;
3. install the default image builder as `ensure_oci_builder` with `auto` does;
4. grant `<name>` read and write on the live Incus socket by a POSIX ACL entry, so an agent that started before the
   membership can use Incus. The entry SHALL be set on the socket only, and never in configuration.

It SHALL print the outcome of each step as JSON on stdout, and exit non-zero naming the first step that failed. A
rerun SHALL redo each step, and change nothing that is already in place.

#### Scenario: A fresh host
- **WHEN** root runs `host-agent setup --user alice` on a host without Incus
- **THEN** Incus and podman are installed, alice is in `incus-admin`, alice's processes can use the Incus socket at once, and the JSON names each step

#### Scenario: Without root
- **WHEN** a user runs `host-agent setup --user alice` without root
- **THEN** it exits 1 saying it needs root, and nothing changes

### Requirement: The launcher's setup command uses the user's own password

`npx @opute/host-agent setup`, run as the agent's user, SHALL:
- resolve the agent binary as `start` does;
- run `sudo <binary> setup --user <user>` with the terminal's input and output, so that `sudo` asks for the user's
  password;
- if the launcher's background agent runs as a service, restart it and wait until it answers.

It SHALL NOT read, store or pass the password, SHALL NOT write a sudoers file or any other standing grant, and
SHALL NOT need an agent identity. Run as root, it SHALL refuse and say to run it as the agent's user. When `sudo`
or the agent's `setup` fails, it SHALL exit with that failure. For a background agent that runs as a process, it
SHALL say that the agent can use Incus now, and that `start --background` picks up anything else.

#### Scenario: A lingering user with a running service
- **WHEN** a user whose agent runs as the user service runs `setup` and types their password once
- **THEN** the agent can create a VM with no logout, no reboot and no manual group change, and `sudo -n` still asks for a password

### Requirement: An agent run as root installs without sudo

When the agent runs as root, its package steps SHALL run the package command directly, not through `sudo -n`.

#### Scenario: Root
- **WHEN** the agent, running as root, installs a package
- **THEN** it runs the command itself, and needs no `sudo` on the host

### Requirement: A refused package step names setup

When a package step the agent runs through `sudo -n` fails because sudo needs a password or the user may not use
sudo, the error SHALL keep sudo's text and name `npx @opute/host-agent setup` as the remedy. This covers the steps
of `install_virtualization_stack`, `ensure_oci_builder` and host-tool installs. `virtualization_stack_absent`
SHALL also name `npx @opute/host-agent setup` beside `install_virtualization_stack`. Other `sudo -n` steps are
unchanged.

#### Scenario: A user with a password
- **WHEN** a user whose sudo asks for a password calls `install_virtualization_stack`
- **THEN** the tool fails with sudo's refusal and names `npx @opute/host-agent setup`
