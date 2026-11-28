# Cutover review packet: Rust 0.3.0 release candidate

For task 6.3: the Host Agent, Platform, release and deployment owners review
one release candidate and the evidence that names it. This packet selects
nothing and authorizes nothing. Go v0.2.4 stays the production owner until
the owners sign below and the responsible owner authorizes cutover through
its normal rollout path (spec, *Cutover requires specification-based
evidence*). The owners signed off on rc7 on 2026-11-21. D53 reopens
review under task 6.3 for the successor candidate (section 6).

Machine-checked form: `make cutover-readiness` (`evidence/cutover/readiness.py`,
items in `evidence/cutover/readiness.json`). Its `candidate` item fails
unless every gate below, the contract receipt and the arm64 receipt ran this
one release set and the Rust sources are unchanged since it was built.

m16 (hardening) replaced the m13b candidate `rust-0.3.0-rc1` with
`rust-0.3.0-rc4`: five defects found by fuzzing, the fault journeys and the
auth review were fixed (section 2a), and every gate reran on the new set.

m18 replaced `rust-0.3.0-rc4` with `rust-0.3.0-rc5`. Two findings first
recorded against 0.4.0 were measured on rc4 and were present there: every
tool the agent ran received its bearer and any provider credential (A4),
and a provider executable's `/mcp` read an oversized body whole (A5), as the
serving relay did (A2). D43 applies their 0.4.0 decisions, D40 and D41, to
0.3.0 (section 2a). Every gate reran on rc5.

m19 replaced `rust-0.3.0-rc5` with `rust-0.3.0-rc6`. A sweep of where each
secret the agent holds goes (argv, file modes, the journal, the store,
responses) found six paths off their place on rc5; D46 states the rules and
D47 to D51 fix them (section 2a). Every gate reran on rc6.

m21 replaced `rust-0.3.0-rc6` with `rust-0.3.0-rc7`. A journey along the
release path (Go v0.2.4, then 0.3.0, then 0.4.0, then a rollback to 0.3.0)
found that 0.3.0's public-MCP connector tools always failed their origin
probe: they asked the agent's own token endpoint for a token without a
secret, which D8 refuses (U1). D52 makes the probe mint its token in process,
as D8 requires (section 2a). Every gate reran on rc7.

m22 kept `rust-0.3.0-rc7`. U1 had hidden because a journey accepted a
failed call. The harness now fails a journey with `unchecked-outcome` when a
tool call or task poll has no assertion deciding its outcome, or returns an
error no assertion expects (`evidence/e2e/README.md`, *Outcomes*). Every
flagged step was classified (section 2a): one journey defect, four expected
refusals, no product defect. Every gate reran on rc7 under the rule.

m23 kept `rust-0.3.0-rc7`. An asserted success is still the tool's own
report. The harness now fails a journey with `unconfirmed-effect` when a
mutation it expects to succeed is not confirmed by a later, independent
observation that checks the effect (`evidence/e2e/README.md`, *Effects*).
All 217 unconfirmed steps on main are confirmed, or opt out with their
reason. Two journey defects were found and no product defect (section 2a).
Every gate reran on rc7 under both rules.

m24 kept `rust-0.3.0-rc7`. Nothing bounded what else a journey's effects
patterns let happen. The harness now fails a journey with `unused-allowance`
when an `allow` pattern matches no change of its own run, or a `persist`
pattern no residue, and with `broad-allowance` when a pattern covers a whole
tree (`evidence/e2e/README.md`, *Allowances*). On main, 122 of 331 allow
patterns and 14 of 24 persist patterns were unused, and 46 were broad; each
now names what its run changes. Five kinds of journey defect were found and
no product defect (section 2a). Every gate reran on rc7 under the three rules.

m25 extends the journey observer to additional host files and runtime state.
It found that provider executables listened beyond loopback (P1). D53
restricts the binding to `127.0.0.1`. The successor candidate is
initially `rust-0.3.0-rc8`, verified under `m25-r1`. PR #67's
supply-chain check then flagged `url` 2.5.8 (RUSTSEC-2026-0592). The
lockfile update to 2.5.9 supersedes rc8 with `rust-0.3.0-rc9`, whose
gates and receipts verify under `m25-r3`.

## 1. The candidate

| Field | Value |
|---|---|
| Name | `rust-0.3.0-rc9` ([`evidence/cutover/candidate.json`](../../../evidence/cutover/candidate.json)) |
| Version | `0.3.0` (the binary's `--version`; D28 makes 0.3.0 the first Rust package) |
| Commit | `0883e47fa7a63a6b7a874e8f7f0f20c72646f2c5` (branch `claude/m25-observer-coverage`) |
| Built | locally with `tools/release/build-artifacts.sh`, `VERSION=0.3.0`; no tag, no publish. The set carries a CycloneDX SBOM, `sbom.cdx.json`, with its own checksum |
| `SHA256SUMS` | `sha256:2679c551c743fb1c09d2b2a360a08bc01375f04f269f97748c99305b63e52e56` |
| `host-agent-linux-x64` | `569a27d3549f677ba227044d5220a0a501bd36ffe7157861810c822e522a62da` |
| `host-agent-linux-x64.gz` | `f20b3f0da43b3bb575b24d9108b908a28a3ce4671e15bba713ef639c36b891f8` |
| `host-agent-linux-arm64.gz` | `705a4bbfafff74dd2208fbd29b1053d5514f53e8793ade9ef2398538484c1c07` |
| `opute-provider-k3s-linux-x64` | `535bd3fa94e360949919ffdb4533929f059cd446adecc237347328aca78826e4` |
| `opute-provider-cloudflare-linux-x64` | `8a4d857191ca770caa22d9b15e47c50c15da93a5534296ed484d37b6f3dfd383` |
| `opute-provider-tailscale-linux-x64` | `abff2d496589dc7fe53164d287ee38e67ee4fe19bc3d26aff4269d13027f4dfc` |
| Catalog revision, standalone | `sha256:9aba4c895695d25c6b8f91aecf06297a813283561bfe308a50cc3569fb20d912` (142 public tools; the site capture from the binary reports the same revision) |
| Catalog revision, platform | `sha256:257a3f615b68b4b889f182659dc3c9aa32540bfa2653d53ece099050884d0483` |
| Upgrade target | `rust-0.3.0-rc9-next`, `0.3.1-e2e`, the same commit |

The dev VM build verifies that the installed binary reports `0.3.0`. Go stays the published v0.2.4 release
(`baseline/source-lock.json`).

## 2. Gates and receipts

All seven runnable gates verified on rc9 under `m25-r3` with the m22
outcome rule, the m23 effect confirmation rule, the m24 allowance rule
and the m25 host observer. The verifier matched all 59 receipts,
including the exact effects paths of the 14 new probes.

| Gate | Journeys | Spec requirements passed | What it proves |
|---|---|---|---|
| e2e-0 | 26 | 25 | The harness can fail: undeclared effects, a broken pass condition, a schema violation, a tool error no assertion expects (`unchecked-outcome`, m22), a mutation nothing confirms or whose confirmation finds nothing (`unconfirmed-effect`, `pass-condition`, m23), and an allowance the run never uses or one that covers a whole tree (`unused-allowance`, `broad-allowance`, m24) are reported as failures, and the VM restores between journeys Fourteen probes identify their exact planted filesystem and runtime effects. |
| e2e-1 | 8 | 34 | Install and first success: the system and user units, the npm launcher (packed locally), tutorial clients, auth and admission refusals with no durable writes, two agents and the writer lock, restart recovery, and migration from Go v0.2.4 with an in-place upgrade |
| e2e-2 | 5 | 32 | Typed domain work: host operations, Incus containers and VMs with ownership, cross-domain plans and cancellation, OCI build/push/run on K3s, PostgreSQL and SQLite data services |
| e2e-3a | 5 | 29 | A three-server HA K3s cluster built only through typed calls: workload, losing one server, quorum loss with fail-closed calls and recovery, and the optional cluster endpoint (Q19) |
| e2e-3 | 3 | 17 | Use cases: cluster discovery through the neutral name, the site deploy recipe, local model serving through the gateway (a test runtime) |
| e2e-4 | 2 | 11 | Cutover: Rust on Go v0.2.4's real state with work in flight, Rust's new work, rollback to Go on Rust's state; SIGTERM, SIGKILL and an in-place upgrade mid-work |
| e2e-6 | 10 | 21 | Host faults and pressure (m16, D31): a full state directory refuses effectful calls and recovers without a restart; a truncated store stops startup and the restored store starts intact; SIGKILL during a plan step and twelve SIGKILLs with tasks in flight leave a whole store; a hung or garbage-printing `incus` ends the call typed and the agent serves on; a clock stepped back an hour keeps tokens and reservations; admission refuses beyond the operation limit and below the floors; a 1 GiB declared body is answered 413 (D29), and so is one sent to the serving relay or to the k3s provider executable (D41, `e2e6.provider-body`); the 15-minute resource budget holds; a recipe step's child holds none of the agent's secrets (D40, `e2e6.child-env`); with a marker for each secret class, OAuth, an LLM relay, a host cluster agent and a public MCP connector leave no secret on any argv, in the journal, the store or a response, and every file holding one is 0600 (D46-D51, `e2e6.secret-sweep`); the connector call now gets past its origin probe (D52) |

Two earlier runs were retired with their cause: `m16-r1` (rc2) when fuzzing
found F5, and `m16-r2` (rc3) when CI's `cargo fmt` check failed and formatting
changed the candidate's source digest (`.parity/retired/m16-r1/`, `m16-r2/`).
In `m16-r3`, the first attempt of `e2e3a.lose-one` was killed by the round's
own 1780 s runner limit before writing any record, and the journey reran once
under the same run id (`.parity/retired/m16-r3-lose-one-timeout/`).
Run `m16-r3` named rc4 and is kept as its record; `m18-r1` named rc5 and is
kept as its record; `m19-r1` named rc6 and is kept as its record; `m21-r1`
named rc7 before the outcome rule and is kept as its record; `m22-r1`
named rc7 under the outcome rule and is kept as its record; `m23-r1`
named rc7 under both rules and is kept as its record; `m24-r1` replaces it
as the rc7 run. One journey start in `m19-r1`
(`e2e1.user-unit-npm`) was refused before it recorded anything, because the
dev VM's ports were still in TIME-WAIT after the previous journey's reboot; it
ran once the ports were free. In `m21-r1` every journey passed on its first
attempt. In `m22-r1` the first attempts of `e2e2.host-ops` and `e2e2.oci`
failed on downloads: the Ubuntu archive served the guest at 20-37 kB/s, and
the package steps' deadlines expired. They were retired with that cause
(`.parity/retired/m22-r1-apt-slow/`) and each reran once under the same run
id after the mirror recovered. In `m23-r1` and in `m24-r1` every journey
passed on its first attempt. In `m25-r1`, the first data journey exposed
an Incus loopback proxy that remains available until guest cleanup.
The attempt was archived at `.parity/retired/m25-r1-e2e2.data-incus-proxy`.
The journey verified the socket against its Incus device and passed on
its single rerun. `m25-r1` named rc8 and is kept as its record; `m25-r3`
replaces it as the rc9 run, and every journey in it passed on its first
attempt.

| Receipt | Where | What it proves |
|---|---|---|
| Contract suites | [`contract-suites.json`](../../../evidence/cutover/contract-suites.json), binary `569a27d3…` | D8 OAuth issuance 24/24, D10 standalone read-only gate 8/8, D11 rejected calls leave no audit writes 3/3, D12 refusal before an operation record 3/3, D13 evidence redaction 4/4 |
| Seam report | [`evidence/seam/m25-rc9`](../../../evidence/seam/m25-rc9) and its validation | D14: 133 compliant capabilities, 17 unported, no gap; the dispatch canary turns the verifier red |
| arm64 clean install | [`arm64/receipt.json`](../../../evidence/cutover/arm64/receipt.json), `host-agent-linux-arm64.gz` `705a4bbf…` | Debian 12 arm64 under emulation: checksum, install, launch, MCP `tools/list` and `get_host_info` with the exact agent id, SIGTERM stop, relaunch, stop, uninstall |
| Reproducible build | `make reproducible-build` (CI job `supply-chain`) | Two clean, offline, `--locked` builds of the agent and the four provider executables are byte-identical |
| Supply chain | `deny.toml`, `make supply-chain` (CI) | cargo-deny: advisories, licences, sources (crates.io only), duplicate versions; exceptions carry their reason (one accepted advisory, Q30) |
| Distribution | [`distribution.json`](../../../evidence/cutover/distribution.json) | Go's published-package read-only canary passes (1/1) on the locally packed 0.3.0 launcher starting the candidate; the site preview from the candidate's catalog equals Go's after the declared renames except in exactly the four tools D28 changed (below); Go's own `check-site` passes from Go v0.2.4 |

The distribution checks map onto tasks 5.1 and 5.2 as follows. All are local.

| Check | Evidence |
|---|---|
| Clean-machine install (x64) | `e2e1.system-unit`, `e2e1.user-unit-npm` (both in m25-r3) |
| Clean-machine install (arm64) | the arm64 receipt |
| Upgrade from Go v0.2.4 | `e2e1.migrate-upgrade` and `e2e4.cutover` |
| Rollback to Go v0.2.4 | `e2e4.cutover` |
| npm launch path from a locally packed tarball | `e2e1.user-unit-npm`; the read-only canary in `distribution.json` |
| Site preview against the candidate catalog | `distribution.json`, `site` |

The candidate's catalog on the committed site fails Go's
`check_site_release_parity`: `site/context/release-catalog.json` is a decision
anchor and must be re-anchored explicitly. That is the 5.2 public-claim step
(M10 finding 1), not done here: no public claim changed.

Site preview tools that differ from Go after the D19–D24 renames, each
decided by the owner:

| Tool | Decision |
|---|---|
| `configure_service_domain`, `remove_service_domain` | D28 (Q28): publish the `uri` descriptor ([bind-standalone-service-domain](../archive/2026-11-28-bind-standalone-service-domain/proposal.md)) |
| `restart_host_service` | D28 (Q23): describe user services only ([privileged-host-service-restart](../archive/2026-11-28-privileged-host-service-restart/proposal.md)) |
| `provision_container` | D28 (Q21): declare the inputs it reads ([declare-read-inputs](../archive/2026-11-28-declare-read-inputs/proposal.md)) |

## 2a. Hardening (m16)

The evidence is under [`evidence/hardening/`](../../../evidence/hardening/README.md).
The inventory lists 25 entry points where untrusted bytes enter the agent;
each is covered by fuzz targets (17, cargo-fuzz on the stable toolchain) or
property tests (proptest), and a unit test fails if an entry loses its
coverage. CI fuzzes every target for 20 s; three local passes ran 60 s per
target, after a first was retired (results in the README, including the
targets that found nothing). m18 added three entry points (the serving
relay, a provider's `/mcp`, the child environment) and two properties, and
ran one more clean 60 s pass on rc5's code (`evidence/m18/fuzz.txt`); m19
ran another on rc6's code (`evidence/m19/fuzz.txt`), and m21 one on rc7's
(`evidence/m21/fuzz.txt`). m22 and m23 changed no Rust code.

| Id | Found by | What | State |
|---|---|---|---|
| F1 | property test | A resource id with Unicode whitespace changed identity on a round trip | fixed, D30 |
| F2 | fuzz `http_wire` | An `Authorization` header with a multi-byte character panicked `/oauth/token`'s connection | fixed |
| A1 | auth review | `/mcp` read the whole body before the 4 MiB check | fixed, D29 |
| F3 | e2e-6 draft | With the state directory full, an effectful call ran and its audit row was silently lost | fixed under D31: refused with `state_storage_full` below 1 MiB free |
| F4 | e2e-6 draft | `/health` ran `incus list` on the thread serving every connection; a hung `incus` stalled the agent | fixed |
| F5 | fuzz `json_document` | A `\u` escape with a sign was accepted (`from_str_radix`); three more decodes had the same defect | fixed |
| A2 | auth review | The model-serving relay forwards a request body without a bound | fixed in rc5, D41 by D43: 32 MiB, 413 beyond; `e2e6.pressure` |
| A4 | m15 review, measured on rc4 in m18 | Every tool the agent ran (incus, kubectl, git, curl, ollama, the `systemd-run` client) inherited its whole environment: `MCP_AUTH_TOKEN`, the OAuth clients and any provider credential | fixed in rc5, D40 by D43: an allowlist at all seven spawn sites; `e2e6.child-env` |
| A5 | m17, measured on rc4 in m18 | A provider executable's `/mcp` read the whole body before the 4 MiB check | fixed in rc5, D41 by D43; `e2e6.provider-body` |
| A3 | auth review | The bootstrap bearer's local-`Host` rule limits audience, not which peer may use it | as specified |
| S1 | m19 sweep, on rc5 | The public-MCP connector's tunnel token was on cloudflared's argv | fixed in rc6, D47 (`TUNNEL_TOKEN`); `e2e6.secret-sweep` |
| S2 | m19 review, unit test | The Cloudflare provider's host-placed connector had its run token in `ExecStart` | fixed in rc6, D48 (`--token-file`, 0600) |
| S3 | m19 review, unit test | The Tailscale join ran `tailscale up --authkey="$auth_key"` | fixed in rc6, D49 (`--auth-key=file:/dev/stdin`) |
| S4 | m19 sweep, on rc5 | `install_cluster_agent` carried the bridge token on the argv of `bash`, `sudo` and `incus exec`, sudo logged it, and the config was 0644 | fixed in rc6, D50 (stdin, 0600); `e2e6.secret-sweep` |
| S5 | m19 sweep, on rc5 | The store kept `ensure_local_llm_relay.upstreamToken` verbatim | fixed in rc6, D51 (`writeOnly`); `e2e6.secret-sweep` |
| S6 | m19, while fixing S2 | The Cloudflare HA connector in a guest had its run token in `ExecStart` of a 0644 unit | fixed in rc6, D48 |
| U1 | m21 upgrade chain, on rc6 | `ensure_public_mcp_tunnel` and `ensure_public_mcp_quick_tunnel` asked the agent's own token endpoint for a secretless `opute-mcp-host` token, which D8 refuses, so every call ended in HTTP 401 after starting the connector | fixed in rc7, D52 (an in-process token, as D8 requires); `e2e4.upgrade-chain` on `rust-0.4.0`, `e2e6.secret-sweep` |
| J1 | m22 outcome rule, on rc7 | `e2e6.store-damage` ran its agent as `opute`, which has no user manager on the VM, so its task failed (`Failed to connect to bus`) while the journey asserted only the status `completed` | journey defect, fixed: the agent runs as root and the task's output is asserted |
| E1-E4 | m22 outcome rule | Failures the journeys meant but did not assert: `tasks/get` of a never-persisted task (`task not found`, Q15); Go v0.2.4's first supervisor call before the user bus is up; the public-MCP connector stopping at its `.invalid` endpoint; `list_configmap_keys` and `list_secret_keys` not implemented (Q18) | expected refusals: each asserts `isError` and its text (Go's call opts out with its reason); [`evidence/m22`](../../../evidence/m22/README.md) |
| J2 | m23 effect rule, on rc7 | `e2e2.data` checked SQLite removal under `~/.opute/databases`, a path the agent never uses (it keeps them under the instance's `databases` root), so the check could never fail and cleanup left the databases | journey defect, fixed: the check, the plans' read-backs and every cleanup use the agent's root |
| J3 | m23 effect rule, its own draft on rc7 | The new read-back of `e2e1.restart`'s resubmission assumed the run stayed `unknown`; the resubmission resumes the same durable run (`running`), and Q15 requires only that it is admitted | journey defect, fixed: same run id, `running` or `completed`; [`evidence/m23`](../../../evidence/m23/README.md) |
| W1 | m24 allowance rule | `e2e2.host-ops` allowed `~/evil`, the file a path-traversal escape would write, so an escape would have passed the effects check | journey defect, fixed: removed |
| W2-W5 | m24 allowance rule | Patterns that could not match (`packages/*`, `users/*`, `groups/*`, kinds the state never records), units stopped before the after-state, patterns covering a whole tree (`files//etc*`, `incus/*`, `system/*`, `files//etc/systemd/system/*`), and `persist` patterns no run left residue for | journey defects, fixed: each pattern names its run's change; [`evidence/m24`](../../../evidence/m24/README.md) |
| P1 | m25 socket observation on rc7 | Provider executables listened on all host interfaces | D53 binds providers to IPv4 loopback. See [m25 evidence](../../../evidence/m25/README.md). |
| O1 | e2e-6 budget | Audit rows are never pruned: about 3.5 KB per call, 78 MB in 15 minutes of heavy load | open in 0.3.0: D42 sets retention for 0.4.0 only (D43) |

Each m18 fix has a test that failed on rc4's code
([`evidence/m18`](../../../evidence/m18/README.md)); each m19 fix has one that
failed on rc5's ([`evidence/m19`](../../../evidence/m19/README.md)); the m21
fix has one that failed on rc6's ([`evidence/m21`](../../../evidence/m21/README.md)).

The full auth walk is [`auth-review.md`](../../../evidence/hardening/auth-review.md).

Resource budget (`resource-budget.json`), on the candidate in `e2e6.budget`
(run `m24-r1`): 25,846 calls in 15 minutes with no error; after a two-minute
warm-up RSS grew 15.6 MB (budget 48 MiB), open FDs and threads did not grow,
and the store grew 3,421 bytes per call (budget 8 KiB; the first budget's
absolute 64 MiB store limit had no measured basis and was replaced; audit
rows are still never pruned in 0.3.0, O1). Peak RSS 95 MB (budget 256 MiB).
The D29 check: a 1 GiB declared body was answered 413 at once, with RSS 43 MB
afterwards. The D41 check: a 1 GiB declared body to the serving relay was
answered 413 in 0.03 s, with RSS 61 MB afterwards (53 MB before); one to the
k3s provider executable's `/mcp` was answered 413 at once, with its RSS
2.6 MB before and 2.8 MB after.

## 3. Declared divergences from Go

Every behaviour in which the candidate differs from Go v0.2.4 by decision.
Full text: the decision table in [milestones.md](milestones.md) and the
linked changes.

| D | Divergence | Decided |
|---|---|---|
| D3 | `host-agent-windows-x64.gz` is not a native execution target (the spec limits native execution to Linux and WSL2); recorded as a parity item | Recorded, owner |
| D8 | OAuth token issuance follows the stricter `oauth-issuance` contract | owner, 2026-10-01 |
| D9 | go-sdk `MCPGODEBUG` switches are not reproduced; Rust behaves as Go with the variable unset | Not reproduced, owner |
| D10 | With standalone mutations disabled, only `read`-effect tools run | owner, 2026-10-02 |
| D11 | Enumerated invalid requests and the closed standalone gate leave no audit writes | owner, 2026-10-02 |
| D12 | A task-aware call refused at binding or admission writes no operation record | owner, 2026-10-02 |
| D13 | Unmarked durable fields follow the stricter projection contract (two named policies) | owner, 2026-10-04 |
| D16 | A failed provider candidate does not displace other providers' family operations | owner, 2026-10-12 |
| D17 | A null provider input-request entry is refused with a decode error; the agent keeps serving | owner, 2026-10-12 |
| D18 | A delegated callback child that never starts leaves no durable row (extends D12) | owner, 2026-10-12 |
| D19, D21, D22 | Provider-neutral host, instance and cluster tool names, with Go aliases | owner, 2026-10-12/14/16 |
| D23 | Provider-neutral OCI selector values | owner, 2026-10-17 |
| D20 | A corrupt zstd block fails as Go does, with declared error text; the decoder is not ported | owner, 2026-10-12 |
| D24 | The PostgreSQL relay token is published `writeOnly` | owner, 2026-10-19 |
| D25 | One writer per instance state: a second agent on the same state is refused (Go and Rust) | owner, 2026-11-01 |
| D26 | hostos, cloudflare, tailscale and k3s providers are Rust executables; ollama stays out (D15) | owner, 2026-11-02 |
| D27 | The spec, not Go, is the authority after the parity record | owner, 2026-11-04 |
| D28 | Q0–Q28 answered: the fixes in Q5, Q7, Q9, Q14–Q17, Q20–Q28; the 14-day rollback window (D54 makes it 5 minutes); 0.3.0 as the first Rust package; npm postponed | owner, 2026-11-07 |
| D28 follow-ups | Q19 (optional HA endpoint, off by default) and Q29 (one workload unit per task) | owner, 2026-11-08 |
| D29 | `/mcp` reads at most 4 MiB of a request body and answers 413 beyond it | owner, 2026-11-10 |
| D30 | A resource id containing any Unicode whitespace is refused | owner, 2026-11-10 |
| D31 | The outcomes of host faults (full state directory, damaged store, failing command, clock step) | owner, 2026-11-10 |
| D40 (by D43) | A process the agent starts gets an allowlisted environment, never a secret-named variable; Go passed its whole environment | Host Agent owner, delegated 2026-11-11 |
| D41 (by D43) | The serving relay reads at most 32 MiB and a provider's `/mcp` at most 4 MiB of a request body, 413 beyond | Host Agent owner, delegated 2026-11-11 |
| D46 | A secret never travels on a command line; a file holding one is 0600 and the agent's user's; the journal, the store and responses carry it only redacted | Host Agent owner, delegated 2026-11-11 |
| D47 | The public-MCP connector gets its tunnel token from `TUNNEL_TOKEN`, not `--token` | Host Agent owner, delegated 2026-11-11 |
| D48 | Cloudflare host-placed and HA connectors read the run token with `--token-file` from a 0600 file | Host Agent owner, delegated 2026-11-11 |
| D49 | The Tailscale join reads its auth key from stdin (`--auth-key=file:/dev/stdin`) | Host Agent owner, delegated 2026-11-11 |
| D50 | The cluster agent's config goes on stdin and is written 0600; Go embedded it base64-encoded in the install script | Host Agent owner, delegated 2026-11-11 |
| D51 | `ensure_local_llm_relay.upstreamToken` is published `writeOnly` | Host Agent owner, delegated 2026-11-11 |
| D52 | The public-MCP connector probes the agent's own resources with an in-process token; Go asked its token endpoint without a secret | Host Agent owner, delegated 2026-11-11 |
| D53 | Provider executables listen on IPv4 loopback at their configured port | Host Agent owner, 2026-11-21 |
| D54 | The rollback window after a host's cutover is 5 minutes, replacing D28's 14 days | owner, 2026-11-23 |

D1 (bit-compatible SQLite), D4–D7, D14 and D15 constrain how the migration
was done or scoped; they change no observable behaviour against Go.

## 4. Not passed, and who unblocks it

| Item | State | Owner | Unblocked by |
|---|---|---|---|
| e2e-5 | blocked | Opute Platform owners | a Platform staging environment with an enrollment identity for the agent (D5); task 5.3 |
| WSL2 | blocked | Opute release owners | a Windows host with WSL2 as a runner (5.1) |
| Q4 | unverified | Opute Platform owners | the owner confirms whether Platform stores hashes |
| Q18 | unverified (deferred) | Host Agent owner | D28 defers it as a new capability; not a cutover blocker |
| npm | published | release owners | `@opute/host-agent@0.3.0` is `latest` (section 8) |
| Public site and catalog claims (5.2) | 0.3.0 catalog promoted | website owner | deploying the site image to the public website (section 8) |
| O1 audit retention | open observation | Host Agent owner | D42 decides it for 0.4.0; D43 keeps 0.3.0 without a new setting. Not a cutover blocker by the spec. A2, A4 and A5 are fixed in rc5, S1 to S6 in rc6, U1 in rc7 (section 2a) |

`make cutover-readiness` lists exactly e2e-5, WSL2, Q4 and Q18 as not passed.

## 5. Cutover and rollback runbook

For the deployment owner, after sign-off. Each step names the journey that
rehearsed it on the dev VM with the candidate (run `m24-r1`). Production
hosts, Platform registration, tunnels and DNS were never touched.

| # | Step | Rehearsed by |
|---|---|---|
| 1 | Verify the release set against `SHA256SUMS` before installing | `e2e1.system-unit` (artifact check), arm64 receipt |
| 2 | On the Go host, keep the unit, binary path, instance root, env file and `OPUTE_REMOTE_AGENT_ID` unchanged | `e2e1.migrate-upgrade`, `e2e4.cutover` |
| 3 | Snapshot the instance state directory after Go stops | not on the candidate: the `m12a` gate (task 6.2) snapshotted isolated copies on an earlier build. `e2e4.cutover` rolls back on Rust's live state without a snapshot |
| 4 | Stop Go with SIGTERM; in-flight policy is Go's: drain requests, cancel running tasks and wait (D12 for tasks still in binding) | `e2e4.cutover` (stopped with an open call, a working task and a running plan), `e2e1.restart` |
| 5 | Replace the binary with `host-agent-linux-x64` from the candidate; keep Go v0.2.4's binary on the host (selectable for 5 minutes, D54) | `e2e1.migrate-upgrade`, `e2e4.cutover` |
| 6 | Start Rust on Go's state; it reconciles per table; read back operations, tasks and plan runs | `e2e4.cutover` |
| 7 | Confirm the writer lock: no second agent on the same state | `e2e1.two-agents`, `e2e4.cutover` (D25) |
| 8 | Confirm first success with the tutorial clients and the exact agent id | `e2e1.tutorial-clients`, `e2e1.auth` |
| 9 | Observe through the window: restart and kill mid-work recover truthfully | `e2e1.restart`, `e2e4.restart` |
| 10 | In-place Rust upgrade during the window | `e2e1.migrate-upgrade`, `e2e4.restart` (to `0.3.1-e2e`) |
| R1 | Rollback, any time within 5 minutes (D54): stop Rust with SIGTERM, put Go v0.2.4's binary back, start Go on Rust's state; every record reports the status Rust last reported | `e2e4.cutover` |
| R2 | After 5 minutes with evidence green: a separate, evidenced decision to retire Go (task 6.4); nothing is removed by this packet | — |

## 6. Sign-off

The 2026-11-21 approval covered rc7 on `m24-r1`. D53 reopened review for
the successor candidate. On 2026-11-23 the owner, who holds all four roles,
re-signed for `rust-0.3.0-rc9` on run `m25-r3` ("I sign off on everything
you recommend"), including the 0.3.0 cutover through the normal rollout
path (goal m26). The rc7 rows stay as the historical record.


The owner, who holds all four roles, signed off in the session on
2026-11-21 ("I'm signing off on your recommendations") and chose to record
it in every row. The approval covers rc7 and its evidence on run `m24-r1`. It does not tag, publish or select a production host:
cutover through the normal rollout path is a separate, explicit step, and Go
stays the production owner until then (task 6.3).

| Owner | Name | Decision | Date | Notes |
|---|---|---|---|---|
| Host Agent | Houman Kamali (wunderous) | Approved: `rust-0.3.0-rc7` | 2026-11-21 | Q18 stays deferred as a new capability (D28); O1 stays open in 0.3.0 (D43) |
| Opute Platform | Houman Kamali (wunderous) | Approved: `rust-0.3.0-rc7` | 2026-11-21 | e2e-5 and Q4 stay open (section 4) |
| Release | Houman Kamali (wunderous) | Approved: `rust-0.3.0-rc7` | 2026-11-21 | WSL2 stays blocked; publishing, npm and the site's catalog claims (5.2) stay separate steps (D28) |
| Deployment | Houman Kamali (wunderous) | Approved: `rust-0.3.0-rc7` | 2026-11-21 | Cutover follows the section 5 runbook when the owner starts it; rollback window 14 days |
| Host Agent | Houman Kamali (wunderous) | Approved: `rust-0.3.0-rc9` | 2026-11-23 | Q18 stays deferred as a new capability (D28); O1 stays open in 0.3.0 (D43); D53 fixes P1 |
| Opute Platform | Houman Kamali (wunderous) | Approved: `rust-0.3.0-rc9` | 2026-11-23 | e2e-5 and Q4 stay open (section 4) |
| Release | Houman Kamali (wunderous) | Approved: `rust-0.3.0-rc9` | 2026-11-23 | WSL2 stays blocked; the owner authorizes publishing 0.3.0 (GitHub release, npm, site catalog) through the normal rollout path (m26) |
| Deployment | Houman Kamali (wunderous) | Approved: `rust-0.3.0-rc9` | 2026-11-23 | Cutover follows the section 5 runbook; rollback window 5 minutes per host (D54, replacing D28's 14 days) |


## 7. Rust 0.4.0 candidate (goals m15, m17, m20, m19, m21, m22, m23, m24 and m25)

Sections 1 to 6 are the 0.3.0 candidate, and its sign-off stands alone.
This section is the next candidate, from the integration branch
`rust-0.4.0`, which reaches main only after the 0.3.0 sign-off. Nothing
here was tagged or published. On `rust-0.4.0`, `evidence/cutover/candidate.json`
names this set and `make cutover-readiness` checks it.

### 7.1 What changed from 0.3.0

Every tool the agent publishes now either works or is withdrawn by
decision. The 0.3.0 seam report listed 17 unported capabilities; the 0.4.0
report (`evidence/seam/m17`) lists 144 compliant, 2 unported and 4
unpublished, with no gap. The two unported ones are internal
(`configure_host_network`, `install_sql_forward_sidecar`) and published in
no mode. The dispatch canary turns the verifier red.

| Tools | Change | Decision |
|---|---|---|
| `list_secret_keys` | Key names of one Secret, never values | D32 (Q18), [implement-list-secret-keys](../archive/2026-11-28-implement-list-secret-keys/proposal.md) |
| `list_configmap_keys` | Key names of one ConfigMap | D33, [list-configmap-keys](../archive/2026-11-28-list-configmap-keys/proposal.md) |
| `inspect_workload` | A fixed projection of one Deployment: env names and references, never values | D34, [inspect-workload](../archive/2026-11-28-inspect-workload/proposal.md) |
| `configure_network` | One bridged NIC on an instance | D35, [vm-bridged-nic](../archive/2026-11-28-vm-bridged-nic/proposal.md) |
| `remove_vm_network_device` | Remove one NIC from the instance's own configuration | D36, [remove-vm-network-device](../archive/2026-11-28-remove-vm-network-device/proposal.md) |
| `register_kubernetes_cluster`, `list_agents`, `install_provider_tools`, `uninstall_provider_tools` | Withdrawn from the catalog | D37, [withdraw-platform-and-legacy-provider-tools](../archive/2026-11-28-withdraw-platform-and-legacy-provider-tools/proposal.md) |
| `stream_vm_console`, `send_console_input`, `resize_console` | The serial console (`incus console`) on a PTY; output pulled from a 64 KiB buffer in `send_console_input`'s new `output` and `closed` | D38, D39, [vm-console-session](../archive/2026-11-28-vm-console-session/proposal.md) |
| `open_assistant_session`, `remove_local_llm_model`, `configure_local_llm_runtime` | As recorded in v0.2.4 (D27) | [recorded-session-and-llm-tools](../archive/2026-11-28-recorded-session-and-llm-tools/proposal.md) |
| `--mode`, Platform defaults and names | Removed. `OPUTE_HOST_ALLOW_MUTATIONS` gates mutations | [platform-neutral-host-agent](../archive/2026-11-28-platform-neutral-host-agent/proposal.md) (PR #43) |

The catalog revision for standalone was re-pinned for D37 and D39, and
again for D51 (m19), to
`sha256:6ceca36091c4fc214fac50a643f9dfad87cb4163fb6ebe8b1913a57286e0178c`.

Goal m17 closed the open observations in this candidate. Sections 2a and 4
are the 0.3.0 candidate, rc5: goal m18 fixed A2, A4 and A5 there too (D43),
and O1 stays open in 0.3.0. The decisions were
delegated by the Host Agent owner on 2026-11-11.

| Id | What | State in 0.4.0 |
|---|---|---|
| A4 (found in m15) | Every process the agent started inherited its whole environment, bearer and provider credentials included | Closed by D40, [child-process-environment](../archive/2026-11-28-child-process-environment/proposal.md): an allowlist at all eight spawn sites, never a secret-named variable |
| A2 (m16) | The serving relay read a request body whole | Closed by D41, [bound-relay-request-body](../archive/2026-11-28-bound-relay-request-body/proposal.md): 32 MiB, 413 beyond |
| A5 (found in m17) | The provider executables' `/mcp` read a body whole before the 4 MiB check | Closed by D41: the SDK's 4 MiB, 413 beyond |
| O1 (m16) | Audit rows were never pruned | Closed by D42, [audit-retention](../archive/2026-11-28-audit-retention/proposal.md): 30 days and 50,000 rows by default (`OPUTE_AUDIT_RETENTION_DAYS`, `OPUTE_AUDIT_RETENTION_ROWS`); finished operations follow after their task's one-hour TTL |

Each fix has a test that failed on rc1's code
([`evidence/m17`](../../../evidence/m17/README.md)).

Goal m19 swept every secret's placement (D46,
[secret-placement](../archive/2026-11-28-secret-placement/proposal.md)) and found the same six
exposures in 0.4.0 as in 0.3.0 (section 2a); `e2e6.secret-sweep` measured
S1, S4 and S5 on rc3 (run `m19-before-040`). All six are closed in rc4 by the
same fixes as in 0.3.0 rc6:

| Id | Exposure | State in 0.4.0 |
|---|---|---|
| S1 | The public site's cloudflared run token on argv | Closed by D47, [public-tunnel-token-environment](../archive/2026-11-28-public-tunnel-token-environment/proposal.md) |
| S2, S6 | The host and HA cloudflared connectors' run token in `ExecStart` | Closed by D48, [cloudflare-connector-token-file](../archive/2026-11-28-cloudflare-connector-token-file/proposal.md): a 0600 token file and `--token-file` |
| S3 | The Tailscale auth key on `tailscale up`'s argv | Closed by D49, [tailscale-auth-key-file](../archive/2026-11-28-tailscale-auth-key-file/proposal.md): `--auth-key=file:/dev/stdin` |
| S4 | The cluster agent's bridge token on argv inside its install script, in sudo's journal entry and in a 0644 config | Closed by D50, [cluster-agent-config-stdin](../archive/2026-11-28-cluster-agent-config-stdin/proposal.md): the config travels on stdin into a 0600 file |
| S5 | `ensure_local_llm_relay`'s `upstreamToken` stored verbatim | Closed by D51, [write-only-relay-upstream-token](../archive/2026-11-28-write-only-relay-upstream-token/proposal.md) |

Each fix has a test that fails on rc3's code
([`evidence/m19/before-040.log`](../../../evidence/m19/before-040.log)).

Goal m22 put the outcome rule (section 1's m22 note) on this line too. Its
own journeys had 78 flagged steps before the round; the findings in 0.4.0
match 0.3.0's ([`evidence/m22`](../../../evidence/m22/README.md)), and none
is a product defect:

| Id | Journeys | Finding | State in 0.4.0 |
|---|---|---|---|
| J1 | `e2e6.store-damage` | Its task failed on the user bus, unasserted | journey defect, fixed as in 0.3.0 |
| E1, E2 | `e2e1.restart`, `e2e4.cutover` | A never-persisted task's `task not found`; Go v0.2.4's first supervisor call | expected; asserted, or opted out with its reason |
| E3 | `e2e6.secret-sweep`, and `e2e4.upgrade-chain`'s three tunnel calls and three re-reads | The connector stops at its `.invalid` public endpoint, past its origin | expected refusal; `isError: true` and the text asserted |
| — | `e2e3.discovery`, `e2e3a.workload`, `e2e3a.lose-one`, `e2e6.child-env`, `e2e7.public-site`, `neutral.reserved` | Steps that returned success with no assertion on it (the key tools, the env edits, the console input, the site's host prerequisites, the provider installs) | each now asserts its result |

Goal m23 put the effect rule (section 1's m23 note) on this line too. Its
journeys had 279 unconfirmed mutation steps before the round. All are now
confirmed by a later observation, or opt out with their reason
([`evidence/m23`](../../../evidence/m23/README.md)). The findings match
0.3.0's, and none is a product defect:

| Id | Journeys | Finding | State in 0.4.0 |
|---|---|---|---|
| J2 | `e2e2.data` | SQLite removal was checked at a path the agent never uses | journey defect, fixed as in 0.3.0 |
| J3 | `e2e1.restart` | m23's own read-back assumed the resubmitted run stayed `unknown`; it resumes | journey defect, fixed as in 0.3.0 |
| — | `e2e2.incus`, `e2e3.serving`, `e2e3a.workload`, `e2e3a.lose-one`, `e2e4.upgrade-chain`, `e2e6.child-env`, `e2e7.public-site`, `neutral.*` | Mutations only 0.4.0 runs: the console, the NIC, the model removal, the ConfigMap and env edits, the release path's writes, plans and relay, the providers' units, the recipe files, the site | each confirmed: a guest read, a file digest, a listening port, `list_configmap_keys`, `inspect_workload` or the fetched page; console input and resize opt out (only the console session sees them) |

Goal m24 put the allowance rule (section 1's m24 note) on this line too.
Before the round, 138 of 386 allow patterns and 17 of 27 persist patterns
matched nothing in their committed run, and 61 covered a whole tree. Each
now names what its run changes ([`evidence/m24`](../../../evidence/m24/README.md)).
The findings match 0.3.0's, and none is a product defect:

| Id | Journeys | Finding | State in 0.4.0 |
|---|---|---|---|
| W1-W5 | as in 0.3.0 | An allowed traversal-escape target, patterns for kinds the state never records, stale units, whole-tree patterns, persist without residue | journey defects, fixed as in 0.3.0 |
| — | `e2e4.upgrade-chain`, `e2e6.child-env`, `e2e7.public-site`, `neutral.*` | Patterns only 0.4.0 runs had: `incus/*`, `system/units/*`, `user/*`, `files//etc/systemd/system/*`, every agent's unit by wildcard, the 0.3.x release in journeys that never unpack it, and persist patterns for the site's build context and instance state, which cleanup removes | journey defects, fixed: the console's VM and its image, the chain's drop-in, each agent's and provider's unit by name; no persist |

The m25 draft expanded the host observer to cover filesystem and runtime
effects. It confirmed the provider listener exposure recorded as P1.
D53 binds the provider executables to IPv4 loopback. The draft also captured
new effects in the neutral-profile, upgrade-chain, console and public-site
journeys. The supply-chain dependency patch that superseded rc8 also
supersedes rc5 with rc6. Every gate verifies on rc6 under `m25-r4`.

### 7.2 The candidate

| Field | Value |
|---|---|
| Name | `rust-0.4.0-rc6`, version `0.4.0`. It includes the patched URL dependency. |
| Commit | `dd38feade924716a539eb613d4a17c0377e3c30c` (branch `codex/m25-observer-040`) |
| `SHA256SUMS` | `sha256:5dacdb8f5e374edfd79399cecb16a340e024eeea61e9c89994de11f5418b6f3e` |
| `host-agent-linux-x64` | `f2dfb569fb82035777f5e40aba33385a0977c663e196ad338b95cf2d5050bc25` |
| `host-agent-linux-arm64.gz` | `d308eb0f0a0c89548c52c4ea389d0cc3f09102d8820dafea65befd10b4c6acd6` |
| Upgrade target | `rust-0.4.0-rc6-next`, `0.4.1-e2e`, the same commit |
| Rollback target | `rust-0.3.0-rc9` (section 1), used by the rollback and upgrade-chain journeys |

Before the build: `cargo fmt` and clippy were clean, a 60 s pass over all
18 fuzz targets found nothing ([`evidence/m25/fuzz-040.txt`](../../../evidence/m25/fuzz-040.txt)),
and the stale grep found no earlier candidate named as current. The 26 hardening entry points include the
console-output reader (m15) and, from m17, the serving relay, the provider
`/mcp` and the child environment, each with a property test.

### 7.3 Gates and receipts

Every gate ran on rc4 under run `m19-r2`, and `evidence/e2e/verify.py --gate`
passes each. Goal m21 changed no 0.4.0 code. It added `e2e4.upgrade-chain`,
pinned the rollback journeys to `rust-0.3.0-rc7` and taught the sweep's scan
which owners a private file may have, so it reran gates e2e-4, e2e-neutral
and e2e-6 on rc4 under run `m21-r2`. Every journey there passed on its first
attempt. Goal m22 changed no 0.4.0 code either; with the outcome rule on,
every gate reran on rc4 under run `m22-r2`. Goal m23 changed no 0.4.0 code.
With the outcome and effect rules on, every gate reran on rc4 under run
`m23-r2`. Goal m24 changed no 0.4.0 code. With the three rules on, every
gate reran on rc4 under run `m24-r2`. Goal m25 widened the host observer and
fixed P1 (D53); every gate reran on rc6 under run `m25-r4`, which is now the
run of every gate. `evidence/e2e/verify.py --gate` passes each.

| Gate | Journeys | Spec requirements passed | New in 0.4.0 |
|---|---|---|---|
| e2e-0 | 26 | 25 | `selfcheck.unchecked-outcome` (m22); `selfcheck.unconfirmed-effect` and `selfcheck.empty-confirmation` (m23); `selfcheck.unused-allowance` and `selfcheck.broad-allowance` (m24); fourteen observer probes, each failing with its exact planted effect (m25) |
| e2e-1 | 8 | 35 | Install on the proposed unit and launcher (below); upgrade to `0.4.1-e2e` |
| e2e-2 | 5 | 38 | `e2e2.incus`: the console journey (open, read the login prompt, resize, detach, no `incus console` left) and the NIC journey (attach, attach again, remove, remove again) |
| e2e-3a | 5 | 33 | `e2e3a.workload`: cluster inspection on the HA cluster through `list_secret_keys`, `list_configmap_keys` and `inspect_workload`; the Q18 workaround is gone |
| e2e-3 | 3 | 19 | `e2e3.serving` calls both LLM tools; `e2e3.discovery` reads K3s's own keys |
| e2e-4 | 3 | 16 | `e2e4.upgrade-chain` (m21): the release path on one host, on the production unit. Go v0.2.4 on Go's unit leaves a run in flight. `rust-0.3.0-rc7` serves that state on the same unit, and installs an LLM relay and a user-scoped public MCP connector with marked tokens. rc4 takes over on the proposed 0.4.0 unit. rc7 is then rolled back onto that unit. At each step, counts and ids reconcile per table, every run, task and operation reads back with the status last reported (Go's in-flight run as `cancelled`), mutations are admitted from the unit, each connector call gets past its origin probe, and no token is in the journal, the store, a non-private file or another process's environment (D52) |
| e2e-6 | 9 | 21 | `e2e6.secret-sweep` (m19): with markers planted for an OAuth grant, an LLM relay, a host cluster agent install and a public MCP connector, no marker is on any process's argv (78 execs traced host-wide), in the journal, in the store or in a response, and every file that holds one is 0600; the environ of the agent's own unit holds its own credentials only. `e2e6.child-env`: `/proc` shows that neither a console's `incus` process nor a recipe step's `systemd-run` client holds the agent's bearer, a provider credential or an `OPUTE_` setting (D40). `e2e6.pressure`: a 1 GiB body to the serving relay is answered 413 in 0.03 s, with RSS at 58 MB (D41). `e2e6.budget` (`m24-r2`): with a 5,000-row bound, 28,154 calls leave exactly 5,000 audit rows one prune interval later, and the store grows 773 bytes per call against 3,421 in 0.3.0 (D42) |
| e2e-neutral | 3 | 13 | Rerun after PR #43's merge; rollback from 0.4.0 to 0.3.0 rc7 |
| e2e-7 | 1 | 5 | `e2e7.public-site` (m20): one `run_host_local_recipe` run brings a K3s Service up at `e2e-m25-r4.opute.io`, which the host fetches over verified TLS; a second run skips every node; a deleted pod is replaced; neither the Cloudflare token nor the tunnel's run token is in any file, journal line or run record; one teardown run removes the guest, the CNAME and the tunnel, and a second skips (D44, D45) |

Retired, with cause (`.parity/retired/`):
- `m15-r1-stale-journeys`: the first attempts of `e2e1.migrate-upgrade`
  and `e2e4.restart` expected the version `0.3.1-e2e`, and `e2e3.discovery`
  expected `not_implemented` from the two key tools. These were journey
  expectations left from 0.3.0, not product defects.
- `m15-r1-neutral-reserved-provider`: the first attempt of `neutral.reserved`
  passed on another build's Cloudflare provider.

Each of these journeys reran once under the same run, on the same build.
Those were rc1's. On rc2:
- `m17-r1-host-restart`: the host machine restarted three journeys into the
  round. No verdict; the dev VM was rebuilt from rc2 and the whole round
  reran as `m17-r2`.
- `m17-r2-quorum-removal-dns`: the first attempt of `e2e3a.quorum-removal`
  failed when the third server could not resolve `github.com` to download
  K3s. Environmental; the journey reran once under `m17-r2` and passed.

On rc3 (`m20-r1`), every journey of the eight earlier gates passed on its first
attempt. One attempt was retired:
- `m20-r1-e2e7-first`: the first attempt of `e2e7.public-site` brought the
  site up and served it, then failed on a recipe defect and three journey
  defects, none in the binary. The teardown recipe removed the tunnel before
  the guest; `remove-host-tunnel` stops only a host-placed connector, so the
  in-cluster connector still held connections and Cloudflare refused the
  delete (code 1022). The recipe now removes the guest first and retries the
  tunnel node; on the rerun it succeeded on attempt 4 of 6. The journey
  deleted the pod without the client capabilities the tool requires, used an
  incus project the agent's guests are not in, and checked a provider tool
  against a catalog read before the providers were installed.

On rc4 (`m19-r2`), one attempt was retired:
- `m19-r2-e2e3a-workload-dns`: the first attempt of `e2e3a.workload` failed
  when a guest could not resolve `get.k3s.io`. Environmental; the journey
  reran once under `m19-r2` and passed in 228 s.

On rc4 under the outcome rule (`m22-r2`), one attempt was retired:
- `m22-r2-endpoint-dns`: the first attempt of `e2e3a.endpoint` failed when
  the K3s provider could not resolve `github.com` for the release checksums,
  and every later step depended on that cluster. Environmental; the journey
  reran once under `m22-r2`.

On rc4 under both rules (`m23-r2`), every journey passed on its first attempt.
So did every journey under the three rules (`m24-r2`), and on rc6 under the
widened observer (`m25-r4`). The partial rc5 round was superseded by rc6 and
archived as `.parity/retired/m25-r2-rc5`.

| Receipt | What it proves |
|---|---|
| Contract suites | Binary `f2dfb569…`. D8 OAuth issuance passes 23/23, D10 7/7, D11 3/3, D12 3/3 and D13 4/4. PR #43 (platform-neutral) removed two 0.3.0 scenarios. `credentials.operator-secret` went because OAuth machine clients now come from `OPUTE_OAUTH_CLIENTS`. `gate.platform-unaffected` went because there is one serving profile and no mode |
| Seam `m25-rc6` | 144 compliant, 2 unported, 4 unpublished, no gap, the red canary, and a rerun that reproduces the report byte for byte |
| arm64 clean install | `host-agent-linux-arm64.gz` `d308eb0f…` |
| Distribution | Go's read-only canary passes on the locally packed 0.4.0 launcher. After the declared renames, the site preview differs from Go's only in the tools D28, D37 and D39 changed and in `run_host_local_recipe`'s description, from which platform-neutral removes the Platform name |

### 7.4 Prerequisite for shipping 0.4.0: the proposed install surfaces

0.4.0 refuses `--mode`. Go's deploy unit, the npm launcher and the site's
catalog capture still pass it. The owners decided on 2026-11-11 that the
0.4.0 gates run on the replacements proposed in
[`evidence/cutover/proposed-0.4.0/`](../../../evidence/cutover/proposed-0.4.0/README.md):

- the unit without `--mode` and with `OPUTE_HOST_ALLOW_MUTATIONS=true`;
- the launcher patch;
- the site capture patch.

The release owners still ship these files. Until they do, 0.4.0 cannot
start from the published unit or launcher (platform-neutral-host-agent task
4.0 stays open). Section 5's runbook applies to 0.4.0 with two changes.
In step 5, install the proposed unit with the binary. R1 rolls back to the
0.3.x binary on the same unit: both settings sets stay in it, and 0.3.x
reads its old ones (`neutral.rollback`).

Measured by `e2e4.upgrade-chain` (m21) on one host:
1. Upgrade from 0.3.0 to 0.4.0: stop the unit, install the proposed unit
   and the 0.4.0 binary on the same instance root, env file and drop-ins,
   and start it. 0.4.0 reconciles 0.3.0's state per table and reads back
   every run, task and operation, including the run Go stopped in flight
   (`cancelled`).
2. Rollback from 0.4.0 to 0.3.0: stop the unit and put the 0.3.0 binary
   back, keeping the proposed unit. 0.3.0 reads 0.4.0's state the same way,
   0.4.0-era work included, and admits mutations from that unit's 0.3.0
   settings.
3. Both directions keep the relay and connector files private (0600, the
   agent's user's). A connector reconciled by one line is reconciled again
   by the other with no second unit. Each line needs its own OAuth settings
   for that: `OPUTE_HOST_OAUTH_CLIENT_SECRET` for 0.3.0 and
   `OPUTE_OAUTH_CLIENTS` for 0.4.0.

### 7.5 Not passed

`make cutover-readiness` on `rust-0.4.0` lists e2e-5, WSL2 and Q4, the same
owners and unblockers as section 4. Q18 is answered by D32 and passes. No
observation from the hardening review is open in 0.4.0.

### 7.6 Sign-off

On 2026-11-24 the owner, who holds all four roles, signed off on 0.4.0 in
the session ("i sign off on 0.40 - take care of #2"): `rust-0.4.0-rc6` as
reviewed on run `m25-r4`, its publication through the release path of
section 8, and shipping the install surfaces of 7.4 (#2). The rc6 source
that ships is the source its gates ran on; only the fuzz harness's lockfile
changed since.

| Owner | Name | Decision | Date | Notes |
|---|---|---|---|---|
| Host Agent | Houman Kamali (wunderous) | Approved: `rust-0.4.0-rc6` | 2026-11-24 | Platform-neutral (no `--mode`); Q18 answered by D32 |
| Opute Platform | Houman Kamali (wunderous) | Approved: `rust-0.4.0-rc6` | 2026-11-24 | e2e-5 and Q4 stay open; the Platform builds its own agent |
| Release | Houman Kamali (wunderous) | Approved: `rust-0.4.0-rc6` | 2026-11-24 | Ship the 7.4 surfaces with the release; WSL2 stays blocked |
| Deployment | Houman Kamali (wunderous) | Approved: `rust-0.4.0-rc6` | 2026-11-24 | Upgrade per 7.4; rollback to 0.3.0 within 5 minutes (D54) |

## 8. Publication (0.3.0, goal m26)

On 2026-11-23/24 the 0.3.0 release went out through the existing release
surfaces ([`evidence/m26`](../../../evidence/m26/README.md)). Nothing was
rebuilt: every published file is one of rc9's, by digest.

| Surface | State | Evidence |
|---|---|---|
| `wunderous/opute-host-agent` release `v0.3.0` | published, tag on `0883e47fa` (rc9's commit) | the 9 files of rc9's set; `SHA256SUMS` `2679c551…` |
| `wunderous/host-agents` release `v0.3.0` (Latest) | published by its Publish workflow from the pin `release/v0.3.0.json` (host-agents #30, #31) | each file fetched, checked against the pin and `SHA256SUMS`, the npm read-only canary passed on it; downloaded again from the public release: all 9 equal the pin |
| `@opute/host-agent@0.3.0` on npm | published, dist-tag `latest`, with provenance | the npm job of the same run, attempt 3, after the owner renewed `NPM_TOKEN` (attempt 1: E404, the expired token; attempt 2: E403, a token without 2FA bypass). `gitHead` is host-agents `730ee336`; the published read-only canary passed every check |
| Site | 0.3.0 catalog captured from rc9's binary (revision `sha256:9aba4c89…`), promoted to stable from the published canary evidence (host-agents #32) | deploying the image to the public website stays with the website owner |
| Go `v0.2.4` | unchanged | the rollback release (section 5) |

The first Publish run for host-agents `v0.3.0` stopped in its release-notes
step on a quoting defect, after the checks and before any release or npm
job. Nothing was published from it, so the unreleased tag was moved to the
fixed commit (host-agents #31) instead of choosing another version.

The dev-VM journeys were not rerun against the public URLs: the published
files are byte-identical to the ones every gate ran on under `m25-r3`, and
the launcher's download path is checked by the canary in the Publish run.
The Platform builds its own agent from source and follows no release
(`evidence/m26/surfaces.json`); moving it to Rust is its owners' rollout
(e2e-5). No host was cut over: each host's cutover follows section 5, and its
5-minute rollback window (D54) starts then.

### 8.1 Publication (0.4.0, 2026-11-24)

0.4.0 went out the same way, from `rust-0.4.0-rc6`'s files
([`evidence/m27`](../../../evidence/m27/README.md)), with the 7.4 install
surfaces shipped in the same host-agents change (#33).

| Surface | State | Evidence |
|---|---|---|
| `wunderous/opute-host-agent` release `v0.4.0` | published, tag on `dd38feade` (rc6's commit) | the 9 files of rc6's set; `SHA256SUMS` `5dacdb8f…` |
| `wunderous/host-agents` release `v0.4.0` (Latest) | published by Publish run 45337632821 from `release/v0.4.0.json` | every file checked against the pin before and after publication |
| `@opute/host-agent@0.4.0` on npm | published, `latest`, with provenance | `gitHead` `29be23dc`; the published read-only canary passed |
| Install surfaces | shipped: the deploy unit without `--mode` and with `OPUTE_HOST_ALLOW_MUTATIONS`, the launcher and the site capture without `--mode` | host-agents #33; the site documents 0.4.0's settings |
| Site | 0.4.0 catalog (`sha256:6ceca360…`, 138 tools) promoted from the canary (host-agents #34); 0.3.0's archived | deploying the image stays with the website owner |
| 0.3.0, Go `v0.2.4` | unchanged | 0.3.0 is 0.4.0's rollback (7.4, D54) |


## 9. Rust 0.5.0 candidate (goal m28, D55)

Sections 7 and 8 are 0.4.0, published. This section is the next candidate,
from branch `claude/m28-impl`. Nothing here was tagged or published.
`evidence/cutover/candidate.json` names this set, and `make cutover-readiness`
checks it.

### 9.1 What changed from 0.4.0

The owner ruled on 2026-11-24 that 0.5.0 keeps no compatibility for the
mutation switch, because nobody depends on it (D55,
[per-client-mutation-authority](../archive/2026-11-28-per-client-mutation-authority/proposal.md)).
Mutation authority now belongs to the caller, not to the agent:

| Caller | Mutates when | Refusal names |
|---|---|---|
| Bootstrap bearer (`MCP_AUTH_TOKEN`, loopback) | the agent was started with `--allow-mutations` | `--allow-mutations` |
| Listed OAuth client (`OPUTE_OAUTH_CLIENTS`) | listed as `id:mutate` and its token has scope `mutate` | `OPUTE_OAUTH_CLIENTS=<id>:mutate` and the scope `mutate` |
| Interactive OAuth client | re-authorized with scope `mutate` and approved by the operator | re-authorization with `mutate` and the operator's approval |
| Provider callback | the call it acts for may mutate. A control-class operation carries no delegation, so its callbacks mutate only while a provider call that is not `read` is running. | the grant of the call it acts for |

- **Scopes.** The scopes are `read` and `mutate`, and `mutate` includes
  `read`. An entry of just `id` grants `read`. The former `mcp` scope fails
  the start. A token request above the client's grant gets `invalid_scope`.
  `oauth pending` and `oauth approve` show the scope, and protected-resource
  metadata lists both scopes.
- **Removed settings.** 0.5.0 no longer reads `OPUTE_HOST_ALLOW_MUTATIONS`,
  `OPUTE_STANDALONE_ALLOW_MUTATIONS` or `OPUTE_AGENT_MODE`. They are not in
  its code, help, errors or install surfaces.
- **Annotations.** Every tool carries `annotations.readOnlyHint`, and every
  non-`read` tool also carries `destructiveHint`, both derived from the
  published effect.
- **Catalog revision.** It is unchanged at `sha256:6ceca360…`, because the
  revision covers the tools' contracts and not their annotations.
- **Tests.** Each scenario had a test that failed on 0.4.0's code
  ([`evidence/m28/before-d55.log`](../../../evidence/m28/before-d55.log)) and
  passes on rc1 ([`after-d55.log`](../../../evidence/m28/after-d55.log)).
- **Callback gap, found and fixed before the round.** A code review found
  that the control-class provider callbacks would have been refused.
  `e2e7.public-site` would have failed on them: its tunnels, public ingress
  and K3s provisioning are 68 control-class operations in the bundled
  catalogs. The fix is the in-flight bound described in the table above.

### 9.2 The candidate

| Field | Value |
|---|---|
| Name | `rust-0.5.0-rc1`, version `0.5.0` |
| Commit | `ddefaa2b00b37b8ba18337ccce4603fbca54fb86` (branch `claude/m28-impl`) |
| `SHA256SUMS` | `sha256:c3129bae49a711c5f3e8b93a6a8e1acb9a17114c0e5b018a38a8e168731e9c9b` |
| `host-agent-linux-x64` | `053396f92c3258f48e3582bdda57cbd72627725b65d6d88db28b7f67727b8eee` |
| `host-agent-linux-arm64.gz` | `c0a5ee6e70e054dcbc149b2ee55cf3f6706ac4e3e143f3d6e35f3d82146f8a77` |
| Upgrade target | `rust-0.5.0-rc1-next`, `0.5.1-e2e`, the same commit |
| Rollback target | `rust-0.4.0-rc6` (published as `v0.4.0`), and `rust-0.3.0-rc9` behind it |

Before the build, `cargo fmt` and clippy were clean, and the stale grep found
no earlier candidate named as current. A 60 s pass over all 18 fuzz targets
found nothing ([`evidence/m28/fuzz-050.txt`](../../../evidence/m28/fuzz-050.txt)).

### 9.3 Gates and receipts

Every gate ran on rc1 under run `m28-r1`, and every journey passed on its
first attempt; no attempt was retired. `evidence/e2e/verify.py --gate`
passes each, and `make cutover-readiness` passes. The candidate record now
also names `rust-0.3.0-rc9` as an earlier rollback target
(`earlierRollbackTargets`), because the rollback journeys go back through
0.4.0 to 0.3.0. Before the round, four draft rounds on rc1's code found only
journey defects: Go cannot start under the 0.5.0 unit, so Go now runs on
its own unit; the rollback journey took the candidate for 0.4.0; tool calls
lacked a `tools/list` first; and a scratch directory was left behind.

| Gate | Journeys | Spec requirements passed | New in 0.5.0 |
|---|---|---|---|
| e2e-0 | 26 | 25 | none |
| e2e-1 | 8 | 35 | Every mutating agent starts with `--allow-mutations`. `e2e1.admission` asserts the bearer's refusal text without the flag. The migrate-upgrade journey runs Go v0.2.4 on Go's own unit. |
| e2e-2 | 5 | 38 | none |
| e2e-3a | 5 | 33 | The K3s provider's host callbacks are admitted under the bootstrap bearer's `--allow-mutations` grant. |
| e2e-3 | 3 | 19 | none |
| e2e-4 | 3 | 16 | `e2e4.cutover` runs Go on Go's unit and Rust on the 0.5.0 unit. `e2e4.upgrade-chain` goes Go v0.2.4, 0.3.0, 0.4.0 on its unit, then 0.5.0 on the 0.5.0 unit, and rolls back to 0.4.0 with its own unit. Every record reads back at each step, and no token appears anywhere. |
| e2e-neutral | 3 | 14 | `neutral.rollback` (9.4): the 0.5.0 binary under 0.4.0's unit is read-only; the upgrade; 0.4.0 alone under the 0.5.0 unit exits; 0.4.0's unit back, then 0.4.0 and 0.3.0 on 0.5.0's state |
| e2e-mutations | 1 | 9 | New gate. `mutations.callers` runs each caller against one mutation: a bearer without the flag is refused and with the flag is admitted; OAuth `read`, `mutate` and unscoped clients; an interactive client approved for `read`, then `mutate`; `mcp` and a token above its grant refused; leftover settings grant nothing. Every refusal's exact text is asserted, and annotations are checked for all tools. |
| e2e-6 | 9 | 21 | none |
| e2e-7 | 1 | 6 | `e2e7.public-site`: the site recipe's control-class tunnel and ingress callbacks are admitted under the in-flight bound |

| Receipt | What it proves |
|---|---|
| Contract suites | Binary `053396f9…`. D8 OAuth issuance passes 23/23, D10 7/7, D11 3/3, D12 3/3 and D13 4/4. The suites start mutating agents with `--allow-mutations`. |
| Seam `m28-rc1` | 144 compliant, 2 unported, 4 unpublished and no gap. The canary turns the verifier red. |
| arm64 clean install | `host-agent-linux-arm64.gz` `c0a5ee6e…` |
| Distribution | Go's read-only canary passes on the locally packed launcher. After the declared renames, the site preview differs from Go v0.2.4's as it did in 0.4.0. The site capture serves read-only with no flag and no mode. |

### 9.4 Install surfaces, upgrade and rollback

0.5.0 refuses neither old setting, but neither grants anything. The release
ships the surfaces in
[`evidence/cutover/proposed-0.5.0/`](../../../evidence/cutover/proposed-0.5.0/README.md),
and the gates ran on them:

- **The unit.** `--allow-mutations` in `ExecStart`, with none of the three
  settings.
- **The launcher.** It forwards `--allow-mutations` and strips both old
  settings.
- **The host-agents change.** It includes the READMEs and the site docs.

`neutral.rollback` measured these steps on one state:

1. **The 0.5.0 binary under 0.4.0's unit.** It serves 0.4.0's state, and its
   bearer is read-only. A mutation is refused with the text that names
   `--allow-mutations`, and nothing it prints names the old settings.
2. **Upgrade.** Install the 0.5.0 unit and binary. 0.5.0 serves at the same
   address on the same state, and the bearer mutates.
3. **Rollback by swapping only the binary does not work.** 0.4.0 exits on
   `--allow-mutations` ("flag provided but not defined") before it serves.
   A rollback must therefore put 0.4.0's unit back together with its binary.
   This is stricter than D55's accepted case ("may come up read-only"):
   without 0.4.0's unit it does not come up at all.
4. **With 0.4.0's unit back.** 0.4.0, and then 0.3.0, serve 0.5.0's state,
   including 0.5.0's own work, and admit mutations from that unit's
   settings. The orchestrator's generated OAuth credential stays the same
   throughout.

The runbook of section 5, with 7.4's changes, applies to 0.5.0 with three
more changes:

- In step 5, install the 0.5.0 unit with the binary.
- R1 restores 0.4.0's unit (from the v0.4.0 host-agents release) together
  with the 0.4.0 binary, within the 5-minute window (D54).
- An OAuth client that must mutate is listed as `id:mutate` in
  `OPUTE_OAUTH_CLIENTS`.

### 9.5 Not passed

`make cutover-readiness` lists only e2e-5, WSL2 and Q4, with the same owners
and unblockers as section 4.

### 9.6 Sign-off

On 2026-11-24 the owner, who holds all four roles, signed off in the session
on `rust-0.5.0-rc1` as reviewed on run `m28-r1`. The sign-off covers its
publication through the release path of section 8 and shipping the 9.4
install surfaces with it.

| Owner | Name | Decision | Date | Notes |
|---|---|---|---|---|
| Host Agent | Houman Kamali (wunderous) | Approved: `rust-0.5.0-rc1` | 2026-11-24 | Per-client mutation authority (D55) |
| Opute Platform | Houman Kamali (wunderous) | Approved: `rust-0.5.0-rc1` | 2026-11-24 | e2e-5 and Q4 stay open |
| Release | Houman Kamali (wunderous) | Approved: `rust-0.5.0-rc1` | 2026-11-24 | Ship the 9.4 surfaces with the release; WSL2 stays blocked |
| Deployment | Houman Kamali (wunderous) | Approved: `rust-0.5.0-rc1` | 2026-11-24 | Upgrade per 9.4. Roll back to 0.4.0 with 0.4.0's unit within 5 minutes (D54). |

### 9.7 Publication (0.5.0, 2026-11-24)

0.5.0 went out through the release path of section 8, from
`rust-0.5.0-rc1`'s files ([`evidence/m28`](../../../evidence/m28/README.md)),
with the 9.4 install surfaces shipped in the same host-agents change (#35).

| Surface | State | Evidence |
|---|---|---|
| `wunderous/opute-host-agent` release `v0.5.0` | published, tag on `ddefaa2b0` (rc1's commit) | the 9 files of rc1's set; `SHA256SUMS` `c3129bae…` |
| `wunderous/host-agents` release `v0.5.0` (Latest) | published by Publish run 45450198950 from `release/v0.5.0.json` | every file checked against the pin after publication |
| `@opute/host-agent@0.5.0` on npm | published, `latest` | `gitHead` `c8e52c0e`; the published read-only canary passed |
| Install surfaces | shipped: the deploy unit with `--allow-mutations` and none of the old settings, and the launcher that forwards the flag | host-agents #35 |
| Site | 0.5.0 catalog (`sha256:6ceca360…`, 138 tools) promoted from the canary (host-agents #36); 0.4.0's archived | deploying the image stays with the website owner |
| 0.4.0, 0.3.0, Go `v0.2.4` | unchanged | 0.4.0 with its own unit is 0.5.0's rollback (9.4, D54) |
