## 1. Decision

- [x] 1.1 Decide (owner, 2026-12-05): D68. A background start runs the agent as a systemd user service, and its token is kept at mode 0600 (Q1 A, Q2 A); Q3–Q7 as recommended; target 0.7.5, launcher only.

## 2. Tests first

- [x] 2.1 Launcher tests in wunderous/host-agents `npm/local-host-agent/index.test.js`, against a fake user manager, that fail against 0.7.4's launcher:
  - the service with its unit and 0600 settings file;
  - an unchanged second start;
  - `stop` removing both files;
  - a foreign unit refused;
  - the process fallback that says so;
  - an earlier daemon moved into the service;
  - the linger hint and `startsAtBoot`;
  - an unhealthy service removed.

  All seven fail on 0.7.4's launcher (7 of 28; `evidence/d68/before-d68.log`), and every test passes on 0.7.5's.

## 3. Launcher

- [x] 3.1 `npm/local-host-agent/index.js`: the service, its settings file, the move of an earlier daemon, the fallback, `stop`, and `mode` and `startsAtBoot` in `status`. `help` and the npm README describe them.
- [x] 3.2 The root README and `docs/troubleshooting.md` describe the service and lingering.

## 4. Evidence and release

- [x] 4.1 Journey `e2e-launcher-service` on the dev VM, with the packed 0.7.5 launcher and the 0.7.4 release binary:
  - a newcomer's 0.7.4 daemon moves into the service;
  - the agent outlives the login that started it once the user lingers;
  - it comes back after a reboot with the same identity, with no login;
  - `stop` removes the service.

  It fails first on the published 0.7.4 launcher (run `m52-before`) and passes on the candidate (run `m52-r4`; `evidence/d68/README.md`).
- [x] 4.2 Release 0.7.5:
  - the host-agents pin `release/v0.7.5.json` names opute-host-agent `v0.7.4`'s files unchanged;
  - tag, Publish, read-only canary, npm `latest`, MCP Registry;
  - the published package runs the service from npm.

  Published 2026-12-06: host-agents#72 (merge `7fad030`), tag `v0.7.5`, Publish run 47683128408 (read-only canary passed first time), npm `latest` 0.7.5, MCP Registry run 47683494256; the site promoted in host-agents#73 (`9f3ace7`) and deployed. From npm, `npx -y @opute/host-agent@0.7.5 start --background --allow-mutations` moved the owner's native agent from a process in the Claude app's scope into `opute-host-agent.service` under `user@1000.service`, with the same identity and `startsAtBoot` true (`evidence/d68/README.md`).
