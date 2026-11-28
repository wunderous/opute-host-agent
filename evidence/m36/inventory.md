# m36 inventory: the OpenSpec changes on main at `be5846e55`

Before m36 there were 72 active changes (62 with every task checked) and 3 archived ones, and one spec (`host-agent-contract`, 10 requirements).
Tasks are counted done/open before m36. "Step" is the change's position in [`archive-order.json`](archive-order.json).

| Change | Tasks done/open | Capability specs its delta touches | Settled in m36 | Result |
| --- | --- | --- | --- | --- |
| `activation-probe-inherits-run-reservation` | 3/0 | runtime-activation | - | archived, step 1 |
| `artifact-download-progress-timeout` | 3/0 | host-artifacts | - | archived, step 68 |
| `atomic-provider-family-publication` | 6/0 | atomic-provider-publication | - | archived, step 8 |
| `audit-retention` | 6/0 | audit-retention | - | archived, step 50 |
| `bind-standalone-service-domain` | 4/0 | service-exposure | - | archived, step 33 |
| `bound-mcp-request-body` | 5/0 | bound-mcp-request-body | - | archived, step 40 |
| `bound-relay-request-body` | 10/0 | bound-relay-request-body | - | archived, step 51 |
| `child-process-environment` | 9/0 | child-process-environment | - | archived, step 52 |
| `cli-operation-commands` | 5/0 | cli-operation-commands | - | archived, step 65 |
| `cloudflare-connector-token-file` | 4/0 | cloudflare-connector-token-file | - | archived, step 55 |
| `cluster-agent-config-stdin` | 4/0 | cluster-agent-config-stdin | - | archived, step 56 |
| `container-runtime-stdout` | 4/0 | container-storage | - | archived, step 31 |
| `core-client-proxy-environment` | 5/0 | core-http-proxy | - | archived, step 37 |
| `declare-read-inputs` | 4/0 | capability-input-schemas | - | archived, step 25 |
| `host-fault-outcomes` | 2/2 | host-fault-outcomes | 2 done (gate e2e-6, m28-r1) | archived, step 41 |
| `implement-list-secret-keys` | 6/0 | list-secret-keys | - | archived, step 23 |
| `incus-access-refusal-names-the-remedy` | 4/0 | incus-access | - | archived, step 69 |
| `incus-project-selection` | 4/0 | incus-project-selection | - | archived, step 21 |
| `inspect-workload` | 6/0 | inspect-workload | - | archived, step 43 |
| `ipv4-wildcard-bind` | 4/0 | mcp-listener | - | archived, step 38 |
| `k3s-aes192-join-key` | 3/0 | k3s-join-material | - | archived, step 36 |
| `k3s-quorum-recovery-retirement` | 3/0 | k3s-membership | - | archived, step 22 |
| `launcher-workload-slice` | 7/0 | launcher-workload-slice | - | archived, step 64 |
| `list-configmap-keys` | 6/0 | list-configmap-keys | - | archived, step 44 |
| `neutral-cluster-tool-names` | 5/1 | neutral-cluster-tool-names | 1 done (M8c closing captures) | archived, step 14 |
| `neutral-host-tool-names` | 8/0 | neutral-host-tool-names | - | archived, step 11 |
| `neutral-instance-tool-names` | 5/1 | neutral-instance-tool-names | 1 done (M8b closing captures) | archived, step 13 |
| `neutral-oci-selector-values` | 7/0 | neutral-oci-selector-values | - | archived, step 15 |
| `nullable-output-schemas` | 4/0 | capability-output-schemas | - | archived, step 26 |
| `per-client-mutation-authority` | 12/0 | host-agent-contract, per-client-mutation-authority, platform-neutral-host-agent | - | archived, step 63 |
| `plan-reservation-inheritance` | 0/12 | plan-reservation-inheritance | 12 done, never checked (PR #12, `6f184bb3b`, M6) | archived, step 6 |
| `platform-neutral-host-agent` | 18/5 | host-agent-contract, platform-neutral-host-agent | 5 done (packet 7.6, repins, `m28-r1`, this archive, PR #43); rollback window rebased on D54 (A2) | archived, step 39 |
| `port-provider-executables` | 11/0 | provider-executables | - | archived, step 18 |
| `privileged-host-service-restart` | 4/0 | host-service-restart | - | archived, step 27 |
| `provider-loopback-listen` | 2/2 | provider-loopback-listen | 2 done (D53 commits, m25, e2e-7 in `m28-r1`) | archived, step 62 |
| `public-tunnel-token-environment` | 4/0 | public-tunnel-token-environment | - | archived, step 57 |
| `reclaim-orphaned-plan-run-reservations` | 4/0 | plan-reservation-inheritance | - | archived, step 20 |
| `reclaim-provider-host-service` | 5/0 | provider-teardown | - | archived, step 66 |
| `recorded-session-and-llm-tools` | 3/0 | recorded-session-and-llm-tools | - | archived, step 48 |
| `redact-unmarked-projections` | 9/0 | evidence-redaction, host-agent-contract | stale contract delta dropped (A1) | archived, step 5 |
| `refuse-before-operation-record` | 4/1 | refuse-before-operation-record | 1 done (M5) | archived, step 4 |
| `refuse-nested-plan-runs` | 4/1 | refuse-nested-plan-runs | 1 done (e2e-7) | archived, step 53 |
| `refuse-null-cloudflare-tunnel-arguments` | 3/0 | cloudflare-null-arguments | - | archived, step 19 |
| `reimplement-host-agent-in-rust` | 18/8 | - | 8 open: the cutover and Go retirement (WSL2, e2e-5, 6.4) | **active** |
| `reject-null-provider-input-requests` | 5/0 | provider-input-refusal | - | archived, step 7 |
| `reject-without-audit-writes` | 5/0 | reject-without-audit-writes | - | archived, step 3 |
| `remove-vm-network-device` | 6/0 | remove-vm-network-device | - | archived, step 45 |
| `report-stopped-clusters` | 4/0 | cluster-discovery | - | archived, step 29 |
| `resource-id-unicode-whitespace` | 4/0 | resource-id-unicode-whitespace | - | archived, step 42 |
| `secret-placement` | 8/0 | secret-placement | - | archived, step 58 |
| `secure-oauth-issuance` | 17/3 | host-agent-contract, oauth-issuance | 3 open: owner question Q-M36-1 | **active** |
| `self-probe-in-process-token` | 4/0 | self-probe-in-process-token | - | archived, step 61 |
| `settle-user-service-supervisor` | 4/0 | host-service-supervisor | - | archived, step 28 |
| `standalone-read-only-gate` | 6/0 | host-agent-contract, standalone-read-only-gate | stale contract delta dropped (A1) | archived, step 2 |
| `state-directory-writer-lock` | 11/0 | state-directory-writer-lock | - | archived, step 17 |
| `tailscale-auth-key-file` | 4/0 | tailscale-auth-key-file | - | archived, step 59 |
| `three-role-capability-seam` | 14/0 | capability-seam | - | archived, step 10 |
| `truthful-ha-endpoint-removal` | 3/0 | tailscale-ha-endpoint | - | archived, step 67 |
| `truthful-interrupted-plan` | 4/0 | host-agent-contract | - | archived, step 34 |
| `truthful-operation-status` | 4/0 | operation-records | - | archived, step 30 |
| `truthful-serving-launch` | 4/0 | serving-assignment | - | archived, step 32 |
| `tunnel-cname-keeps-other-records` | 3/0 | cloudflare-tunneling | - | archived, step 70 |
| `typed-ha-endpoint` | 8/0 | typed-ha-endpoint | - | archived, step 24 |
| `unadmitted-callback-task-record` | 3/0 | unadmitted-callback-task-record | - | archived, step 9 |
| `validation-only-node-validates` | 5/0 | validation-only-node-validates | - | archived, step 54 |
| `vm-bridged-nic` | 6/0 | vm-bridged-nic | - | archived, step 46 |
| `vm-console-session` | 7/0 | vm-console-session | - | archived, step 49 |
| `withdraw-platform-and-legacy-provider-tools` | 6/0 | withdraw-published-tools | - | archived, step 47 |
| `workload-unit-per-task` | 4/0 | host-agent-contract | - | archived, step 35 |
| `write-only-relay-token` | 7/0 | write-only-relay-token | - | archived, step 16 |
| `write-only-relay-upstream-token` | 4/0 | write-only-relay-upstream-token | - | archived, step 60 |
| `zstd-corrupt-block-error-text` | 5/0 | zstd-corrupt-block-error-text | - | archived, step 12 |
| `mode-free-spec-wording` (new) | 3/0 | mcp-listener, reject-without-audit-writes, service-exposure, standalone-read-only-gate | spec text only (A4) | archived, step 71 |
| `self-probe-follows-n4` (new) | 3/0 | self-probe-in-process-token | spec text only (A5) | archived, step 72 |
