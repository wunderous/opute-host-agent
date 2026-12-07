## 1. Decision

- [x] 1.1 Decide (owner, 2026-12-06): D69. `setup` prepares a host with the user's own password, and refusals name it; Q1–Q8 as recommended; target 0.8.0.

## 2. Tests first

- [ ] 2.1 Agent tests that fail on 0.7.4:
  - the `setup` command refuses without root, without `--user`, and for `root`;
  - an agent run as root installs without `sudo`;
  - a `sudo -n` refusal names `npx @opute/host-agent setup`;
  - the socket refusals and `virtualization_stack_absent` name it;
  - the socket ACL entry encodes the user with read and write.
- [ ] 2.2 Launcher tests in wunderous/host-agents that fail on 0.7.5:
  - `setup` runs `sudo <binary> setup --user <user>` in the terminal, without an agent identity;
  - it restarts the running service and waits for health;
  - it fails with `sudo`'s exit code;
  - it refuses to run as root.

## 3. Agent

- [ ] 3.1 `host-agent setup`: Incus, the `incus-admin` membership, the image builder, and the socket ACL entry, through `install_incus_stack` and `ensure_builder`; JSON on stdout.
- [ ] 3.2 Root installs without `sudo`. The refusals name `setup` (Q5), and the incus-access requirement is modified.

## 4. Launcher and docs

- [ ] 4.1 `npx @opute/host-agent setup`, `help`, and the npm README.
- [ ] 4.2 The README quickstart, `docs/troubleshooting.md`, and the site's install and troubleshooting pages.

## 5. Evidence and release

- [ ] 5.1 Journey `e2e-setup` on the dev VM: a newcomer with sudo that asks for a password, and a lingering service agent, goes from refusals that name `setup` to a running VM. It uses `setup` with the password typed once, and has no logout or group fix. Afterwards there is no standing sudo grant, and a rerun of `setup` succeeds. It fails first on 0.7.5.
- [ ] 5.2 Release 0.8.0:
  - candidate `rust-0.8.0-rcN`, and the GitHub release;
  - the host-agents pin, tag, Publish, read-only canary, npm `latest`, MCP Registry, and the site.
- [ ] 5.3 Run `setup` on the owner's workstation instead of the sudoers drop-in; update `.agents/native-install.md`.
