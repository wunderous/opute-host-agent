# Milestones and end-to-end validation plan

This document breaks the port into ordered milestones and defines the
end-to-end (E2E) evidence each one must produce. It refines
[tasks.md](tasks.md); the task IDs remain the gate of record, and every
milestone below names the task IDs it closes. Like the rest of this change, it
is a plan. It does not claim that any milestone has started or passed.

> **D27 (owner, 2026-11-04): Rust follows the spec, not Go parity.** The
> parity evidence committed for m0–m6, m8a–m8f, m10, m12a, m12b, d25 and m9
> is the historical record of this plan. Its gates are not rerun, and no new
> Go baseline is captured. From D27 on, the authority is the contract spec,
> the accepted decisions and the frozen v0.2.4 record; CI runs the Rust-only
> suites, and M13 is gated by the spec-based E2E journeys (e2e-1 to e2e-5).
> Sections 1–5 describe the parity method as it was used
> ([`rust-spec-authority`](../2026-11-07-rust-spec-authority/proposal.md)).

> **D60 (owner, 2026-11-29): done.** Every host runs a Rust release. Go is
> retired: its source, tests and toolchain left host-agents, and its published
> v0.2.x releases stay. WSL2 is an accepted gap. The Platform E2E run
> (`e2e-5`) moved to `platform-e2e-validation`. This change is archived with
> every task closed (goal m42, `evidence/m42/README.md`).

Facts about the Go baseline cited here were read from the pinned tree
`ace7013df17528fee1bed13a1d70a132d6c5eb9b`. Milestone 0 must re-verify them
into the machine-readable inventory before anything depends on them.

## 1. Why the plan is shaped this way

Two properties shape the sequence:

1. **A differential harness comes first.** "Parity" is only checkable if the
   same scenario runs against Go and Rust and a machine compares the results.
   If each milestone wrote its own ad-hoc tests, we would be comparing Rust
   against our memory of Go. Milestone 0 therefore builds one harness, proves
   it can detect differences, and every later milestone only adds scenarios.
2. **Order follows dependency and blast radius.** Read-only wire behavior is
   cheap to compare and has no side effects. Mutations, plans, providers, and
   durable state build on it and carry real risk. Each milestone ratchets:
   earlier scenarios keep running, so a later change cannot silently regress
   an earlier boundary.

```text
 M0  harness + inventory + verifier   (nothing runs in Rust yet)
  │
 M1  skeleton, CLI, config, lifecycle ─────────────┐
  │                                                │
 M2  HTTP transport, auth, MCP wire                │  read-only,
  │                                                │  shim fixtures only
 M3  catalog + read-only host tools ───────────────┘
  │
 M4  admission, resources, tasks, cancellation      rejects before effects
  │
 M5  durable state + redaction                      ◄── needed by M6/M7
  │
  ├────────────► M6  recipes + one plan executor
  │                    │
  └────────────► M7  provider lifecycle (hosts unchanged Go providers)
                       │
 D14 seam revision of M1–M7 capabilities (no seam gap left)
  │
 M8  mutating domain operations (8a…8f, one domain at a time)
  │
 M9  provider executables in Rust (optional; per-provider decision)
  │
 M10 packaging, installer, npm launcher, site
  │
 M11 real clients + Platform integration
  │
 M12 state conversion, soak, cutover rehearsal
  │
 M13 owner cutover decision  ──►  (later, separate) Go retirement
```

M6 and M7 can proceed in parallel once M5 has passed. M8 domains can be split
among contributors once M4–M7 and the D14 seam revision have passed.

## 2. The E2E harness: one design, used by every milestone

### 2.1 Twin runs against isolated, identical fixtures

```text
                    scenario (YAML/JSON, versioned)
                               │
               ┌───────────────┴───────────────┐
               ▼                               ▼
   ┌───────────────────────┐       ┌───────────────────────┐
   │ Go reference binary    │       │ Rust candidate binary  │
   │ built from pinned SHA  │       │ built from this repo   │
   │ ID: parity-go-<run>    │       │ ID: parity-rs-<run>    │
   │ port, token, state dir │       │ port, token, state dir │
   │ all distinct           │       │ all distinct           │
   └──────────┬────────────┘       └──────────┬────────────┘
              │ PATH / *_BINARY_PATH           │
              ▼                                ▼
   ┌───────────────────────┐       ┌───────────────────────┐
   │ recording shims        │       │ recording shims        │
   │ incus systemctl helm … │       │ (identical scripts)    │
   │ → trace.jsonl          │       │ → trace.jsonl          │
   └──────────┬────────────┘       └──────────┬────────────┘
              ▼                                ▼
      observations: exit code, stdout/stderr, HTTP status/headers,
      JSON-RPC bodies, task event streams, shim traces, SQLite rows,
      files + modes, listening sockets, log lines
               └───────────────┬───────────────┘
                               ▼
               canonicalize → mask declared volatile fields
                               ▼
                 diff → parity item (pass | fail | unverified)
                               ▼
                 evidence bundle → parity manifest → verifier
```

The rules come from the design and are not optional:

- **Same scenario, separate worlds.** Go and Rust never share a state
  directory, port, identity, credential, or mutable external resource. Each
  side receives a fresh copy of the same fixture.
- **Canonical comparison.** JSON is compared structurally (key order does not
  matter; array order matters unless the contract says it is a set). Volatile
  values such as timestamps, generated IDs, ports, and durations are masked
  only through **typed, per-field declarations** in the manifest (for example
  `result.operationId: uuid-v4`). An unmasked difference fails. Regex masks
  over whole payloads are not allowed.
- **Masked values keep their shape.** A masked field must still validate
  against its declared type. Masking a timestamp must not hide a missing
  timestamp.
- **Each run has a provenance record:** Go SHA and tree, Rust commit, binary
  hashes, fixture hashes, scenario hash, mode, provider set, and catalog
  revision. The verifier rejects evidence whose provenance does not match the
  manifest.

### 2.2 Fixture classes

| Fixture | What it is | Used for | Mutation risk |
| --- | --- | --- | --- |
| **Recording shims** | Scripted stand-ins for `incus`, `systemctl`, `apt-get`/`apt-cache`/`dpkg`/`dpkg-query`, `podman`, `buildah`, `helm`, `kubectl`, `ollama`, `curl`, `sudo`, `cloudflared`, `tailscale`. Each appends `{argv, env-allowlist, stdin-hash, cwd}` to a JSONL trace and replays a scripted response. Scripts can inject exit codes, delays, partial output, or a block-until-signal via a FIFO. This extends Go's own `writeIncusFixture` pattern in `test/modes/packaged_test.go`. | M1–M8 T1 runs; fault injection | None |
| **Fake provider** | A small MCP Streamable HTTP server that speaks the provider plugin contract (`schemas/opute-provider-plugin.v1.json`) with scripted misbehavior: bad manifest, schema drift, slow or failing readiness, crash mid-activation, unauthorized callbacks. | M7 | None |
| **Real Go providers** | The pinned `opute-provider-{k3s,cloudflare,tailscale,ollama,hostos}` executables, unchanged, with shimmed external tools and without real credentials. | M7, M9 | None at T1 |
| **Disposable sandbox** | Two throwaway VMs cloned from one golden snapshot, with nested Incus, systemd, and optionally k3s. One VM serves Go and one serves Rust. They are destroyed after each run. | M3, M8, M12 T2 runs | Contained |
| **Clean machines** | Fresh Ubuntu LTS and Debian VMs (x64 and arm64) and a WSL2 Windows runner, with no prior Opute state. | M10 | Contained |
| **Real clients** | Headless `codex exec` (legacy handshake), an MCP 2026-07-28 client, `pkg/hostagentclient`, and the npm launcher. | M2, M10, M11 | None |
| **Platform staging** | A dedicated Rust validation identity enrolled in a non-production Platform. | M11 | Staging only |

A Go call that bypasses `PATH` or a `*_BINARY_PATH` override, for example by
using an absolute path or a socket API, cannot be recorded by a shim. The M0
inventory must list every such call. Its effects are then verifiable only at
T2, and the inventory records that explicitly.

### 2.3 Evidence tiers

| Tier | Runs where | Cadence | Proves |
| --- | --- | --- | --- |
| **T0** | Rust unit/contract tests plus Go focused tests as a reference | every commit | Internal correctness. It is **never** parity evidence on its own. |
| **T1** | Twin processes plus shims on one CI machine | every PR | Wire, CLI, catalog, admission, plan-trace, and state-shape parity; zero unintended external calls |
| **T2** | Twin disposable sandboxes | nightly, and required at milestone exit | Real external effects, cleanup parity, crash/restart on real resources |
| **T3** | Clean machines, real clients, Platform staging | at milestone exit (M10+) | Operator journey, published-artifact path, Platform boundary |
| **T4** | Rehearsal on isolated copies of real state | M12 | Conversion, rollback, soak |

**Time limit (owner rule, 2026-11-01):** no single validation step in any
milestone takes more than 30 minutes of wall clock. A step that would run
longer is split or shortened, never extended.

**Repeats (owner rule, 2026-11-01):** one run is the default for every
suite. Three runs are the maximum, used only where repetition is the
evidence: the Go/Go self-validation suites (T1 and T2), which prove the
harness is deterministic, and a scenario under flake investigation. Go/Rust
suites, rehearsals, distribution rounds, M5 shape and migration, and owning
Go tests run once. The earlier ×20 and ×5 counts are retired; evidence
captured under them stays valid.

### 2.4 Reuse Go's black-box suites as an oracle

Some Go suites already drive a binary from outside, so they run **unmodified**
against the Rust binary. That makes them free, independent parity checks:

| Go suite | Binary hook | Use |
| --- | --- | --- |
| `test/standalone` (HTTP contract, isolation/shutdown, invalid-config exit, `--transport` rejection) | `OPUTE_STANDALONE_BINARY` | M1–M3, then every PR |
| `npm/local-host-agent` canaries (`index.test.js`, published-readonly-canary) | `OPUTE_HOST_AGENT_BINARY` | M10 |
| `test/live` (`-tags=integration`, VM lifecycle, reset stack) | built Linux binary | M8b at T2 |
| `test/modes/packaged_test.go` | builds from source, so the harness must supply a binary override | M1 |

The in-process suites (`test/compliance`, `test/contract`, and the
`internal/hostmcp` tests) construct Go servers directly, so they cannot see a
Rust binary. M0 re-expresses each externally observable assertion they make as
a black-box harness scenario. Each one then keeps its Go test name as a
traceability anchor.

### 2.5 Harness self-validation (the harness must be able to fail)

A differential harness that always passes proves nothing. It must pass these
checks before it gates anything:

1. **Go-vs-Go is green and deterministic.** Run every scenario 3 times with
   Go on both sides. Any flake is a harness bug or a missing volatile-field
   declaration, and it is fixed before M1.
2. **Mutation canaries go red.** A set of deliberately broken Go builds (a
   patch overlay applied in the harness, never pushed to Go) must each be
   caught by the named scenario. Examples: one changed tool description, one
   extra tool, `401` changed to `403`, a missing `WWW-Authenticate`, a legacy
   method added to the bypass list, one extra `incus` argv token, one
   secret-bearing field left unredacted, one plan node state reordered. A
   canary that stays green is a harness gap.
3. **Missing evidence is a failure.** Deleting one evidence file, changing a
   provenance hash, or marking a live check `blocked` must make the verifier
   fail or report `unverified`. It must never report a pass.

### 2.6 Cross-cutting invariants that every milestone reruns

These scenarios join the suite as soon as the relevant surface exists. After
that they run on every PR:

| ID | Invariant | Check |
| --- | --- | --- |
| X1 | No listener before ready | Poll the port at 1 ms intervals during startup under every failure case; a failed startup never accepts a TCP connection on `/mcp`. |
| X2 | Rejected calls have no effects | For every rejected call, the shim trace is empty (or read-only verbs only), and no rows appear in `operations`, `plan_runs`, or `capability_invocations`. |
| X3 | Secret canary | Every write-only field receives a unique random canary. `grep -r` across the state dir (DB, `-wal`, `-shm`), logs, stdout/stderr, HTTP responses, and task events finds zero hits. Only the shim that legitimately receives the secret may see it. |
| X4 | Exact identity | `OPUTE_REMOTE_AGENT_ID` appears byte-for-byte in every place Go puts it. Hostnames and fingerprints never replace it. Whitespace-padded and ambiguous IDs fail the same way Go fails. |
| X5 | Catalog stability | Any change to the Rust catalog snapshot for any mode or provider matrix cell must come with a reviewed manifest update. |
| X6 | No phone-home | While the twin runs, egress is captured (network namespace or proxy log). Rust opens no connection that Go does not open. |

## 3. Milestones

Every milestone lists its **scope**, the **E2E validations** that must pass, and
its **exit gate**. The exit gate is a verifier run over the manifest subset
the milestone owns, plus every earlier milestone's subset. It is never a
manual checkbox.

---

### M0: Parity harness, inventory, and fail-closed verifier

**Closes:** 0.1, 0.2, 0.3, 0.4, 0.5. **Rust runtime code:** none.

**Status:** harness, inventory and verifier are implemented, and the M0 gate passes. See
[evidence/m0/README.md](../../../../evidence/m0/README.md) for results, findings and the
explicit gaps that remain, including the owner review for task 0.5.

**Scope**

- Build the Go reference reproducibly from the pinned SHA. Record the binary
  hash and verify that SHA and tree match `baseline/source-lock.json`.
- Machine-readable inventory under `baseline/inventory/`:
  - `cli.json`: subcommands `standalone | serve | public-mcp | recipe
    {validate,apply,status} | provider … | help`, every flag, `--check`, exit
    codes, and usage text. It must include the flags the npm launcher passes
    (`--mode=standalone --transport=http`).
  - `env.json`: every `OPUTE_*`, `HOST_MCP_*`, and `MCP_AUTH_TOKEN` variable
    with its default, precedence (env file versus environment versus flag),
    and mode dependence. It covers mode-dependent defaults such as port 3014
    in standalone versus 3004 in platform, bind 127.0.0.1 versus 0.0.0.0, the
    instance root layout, and tenant `local`. It also covers retired
    variables that must be *rejected*, such as `OPUTE_REVERSE_TUNNEL` and
    `OPUTE_HOST_WS_URL`, and `OPUTE_TRANSPORT` values other than `http`.
  - `http.json`: routes, auth modes (bearer token and the OAuth authorization
    server: PRM, AS metadata, authorize, token, revoke, CIMD fetch with SSRF
    rejection), origin/DNS-rebinding rules, and the ADR 0011 legacy method
    set.
  - `catalog/<mode>/<provider-set>.json`: authenticated `tools/list` captures
    for each matrix cell (§4). Each capture records effect, approval,
    idempotency, resource bindings, `resourceCost`, conditional availability,
    and catalog revision, plus the prefixed-name variant
    (`OPUTE_MCP_PREFIX_TOOL_NAMES`).
  - `state.json`: every SQLite store and table (`operations`, `plan_runs`,
    `active_runtimes`, `provider_generations`, `capability_invocations`,
    `resource_registry`, `active_capabilities`; authz `clients`, `codes`,
    `tokens`; the sqlite-database domain files), its columns, migrations
    (including the `PRAGMA table_info`-driven column upgrades), and the
    file-mode expectations.
  - `effects.json`: every external command and API the Go agent reaches,
    tagged `shimmable` or `T2-only`.
  - `plans.json`: recipe schema versions, node states, retry, readiness,
    compensation, and the fixtures in `test/fixtures` and `plugins/*/recipes`.
  - `distribution.json`: release artifact names (`host-agent-linux-{x64,arm64}[.gz]`,
    `host-agent-windows-x64.gz`, provider binaries), `SHA256SUMS`, systemd
    units, sudoers, npm launcher download and verify logic.
- The harness (§2): twin runner, shims, fake provider, canonicalizer, typed
  masks, evidence bundle format.
- `parity-manifest.json` and a verifier (`make parity-verify`) that fails
  closed on missing, stale, malformed, or failing items. The verifier writes
  `verify` into `.agents/decisions/rust-cutover-parity-gate.json`.

**E2E validations**

1. Go-vs-Go: every captured scenario is green 3 times in a row (§2.5.1).
2. Mutation canaries: each one fails its named scenario (§2.5.2).
3. Verifier negative tests: missing, stale, and blocked evidence all fail (§2.5.3).
4. Inventory cross-check: every tool name in the Go dispatch registry, every
   `catalog.go` / `standalone.go` descriptor, and every `schemas/*.json` entry
   maps to an inventory item with an owner and a scenario. An unmapped item
   is a failing gap, not a warning.
5. Every conflict found between prose and typed behavior is recorded as an
   explicit item with a decision.

**Exit gate:** the verifier is green for the harness self-tests and reports
**every** Rust item as `unverified`, not missing. The inventory has zero
unowned surfaces.

---

### M1: Rust skeleton, CLI, configuration, lifecycle

**Closes:** 1.1, 1.3, 2.1. **Depends on:** M0.

**Status:** implemented; the `m1` gate passes. See
[evidence/m1/README.md](../../../../evidence/m1/README.md).

**Scope:** workspace (binary plus only the contract, core, host, and server
modules that real edges justify); formatting, lint, test, and reproducible
build; CLI and config parsing with identical precedence; `--check`; ordered
startup and reverse-order shutdown; signal handling. `/mcp` serves nothing yet
beyond what M2 adds.

**E2E validations (T1)**

1. **CLI differential matrix:** every subcommand × flag × env combination in
   `cli.json` and `env.json`, including invalid ones. Compare exit code,
   normalized stdout/stderr, created files and their modes, and the absence
   of created files on failure.
2. **Fail-closed startup matrix:** missing, empty, or whitespace-padded
   `OPUTE_REMOTE_AGENT_ID`; bad mode; invalid `OPUTE_TRANSPORT`; retired
   `OPUTE_REVERSE_TUNNEL` / `OPUTE_HOST_WS_URL` / `OPUTE_CPC_TOKEN`; port in
   use; unwritable state dir; malformed env file. Each case must produce an
   identical exit and pass X1 (no listener).
3. **Defaults:** standalone binds `127.0.0.1:3014`, platform binds
   `0.0.0.0:3004`, instance-root paths match, and mutations are off by
   default. Check the actual sockets with `ss -ltnp`.
4. **Lifecycle:** fault-inject each startup stage (state open, authz open,
   catalog build, listener bind). Assert reverse-order cleanup with no
   leftover lock files, sockets, or child processes. SIGINT and SIGTERM
   during idle and during a slow shim call must produce the same exit code
   and the same shutdown log as Go.
5. **Go oracle:** `test/standalone` `TestStandaloneInvalidConfigurationExitsBeforeMCP`
   and `TestDeprecatedTransportFlagIsRejectOnly` pass against the Rust binary.
6. **Two agents on one machine:** Go and Rust run at the same time with
   distinct IDs, ports, tokens, and state. Neither reads the other's state,
   and neither infers its ID from the machine.

**Exit gate:** CLI, env, and lifecycle manifest items green; X1 and X4 green.

---

### M2: HTTP transport, authentication, MCP wire

**Closes:** 2.2. **Depends on:** M1.

**Status:** implemented; the `m2` gate passes. See
[evidence/m2/README.md](../../../../evidence/m2/README.md). Three scope changes,
each recorded there:

- OAuth token issuance (`/oauth/authorize`, `/oauth/token`) follows the
  stricter `secure-oauth-issuance` change (D8), a declared divergence from Go.
  At the M2 merge Rust refused issuance with 501; that change replaces it,
  with its own Rust contract suite and Rust canaries in the `m2` gate (see
  [evidence/oauth-issuance/README.md](../../../../evidence/oauth-issuance/README.md)).
  Bearer validation, metadata, revocation and the shared token store stay
  under Go parity.
- Item 5's packaged Go tests (`TestPackagedShapeStandaloneHTTPContract`,
  `TestStandaloneHTTPIsolationAndShutdown`) assert catalog contents and a
  task round trip, so they move to M4. The `test/compliance` assertions that
  M2 owns are black-box corpus scenarios.
- Item 6 uses the official go-sdk client as the real client. Codex and other
  third-party clients need the catalog and move to M3.

**Scope:** `/health`, `/mcp` Streamable HTTP, MCP `2026-07-28`
(`server/discover`, headers, `_meta` protocol keys), bearer auth, the OAuth
authorization server and its SQLite store, origin and localhost protection
(including the `OPUTE_MCP_DISABLE_LOCALHOST_PROTECTION` opt-in), the bounded
ADR 0011 legacy gate, the tool-name prefix option, `tasks/get` inline results,
`tasks/list` unsupported, and resources not advertised.

**E2E validations (T1, plus T3 for clients)**

1. **Wire corpus replay:** one versioned corpus (initial target: 500+ requests),
   replayed against both binaries. It combines hand-written cases with
   generated combinations: missing or wrong `Mcp-Method` and
   `MCP-Protocol-Version`; mismatched `_meta`; malformed JSON-RPC; batches;
   notifications; wrong `Content-Type` and `Accept`; oversized bodies; unknown
   methods; GET and DELETE on `/mcp`. Compare status, the header allowlist
   (`WWW-Authenticate`, `Content-Type`, MCP headers), and canonical bodies.
2. **Auth matrix:** no token, wrong token, correct token, `/health` without a
   token (always open), and token reuse after revoke. Run the full OAuth
   journeys over real HTTP: dynamic client via CIMD, PKCE S256 authorize, code
   exchange, code replay rejection, client credentials, revoke. Include SSRF
   rejection for loopback, link-local, and private CIMD URLs, and a
   non-loopback native redirect rejection.
3. **Legacy gate bound (ADR 0011):** flag off, so `initialize` is rejected.
   Flag on, so every listed legacy method is admitted without modern
   metadata, while `server/discover`, `tasks/*`, and every unlisted method are
   still validated. Every method in the inventory is exercised in both flag
   states. That covers the whole method list, not a sample.
4. **Origin and rebinding:** loopback origin, matching host origin, foreign
   origin, public `Host` header with and without the disable opt-in.
5. **Go oracle:** `test/standalone` `TestPackagedShapeStandaloneHTTPContract`
   and `TestStandaloneHTTPIsolationAndShutdown` pass against Rust. The
   `test/compliance` assertions (auth protects `/mcp` but not `/health`,
   `tasks/list` unsupported, `tasks/get` inline, resources not advertised,
   input-required round trip) pass as black-box scenarios.
6. **Real clients (T3):** a modern MCP client completes discover →
   `tools/list`. Headless `codex exec` connects with the legacy flag on and
   fails with the same error as Go with the flag off.
7. **Authz state:** the OAuth store written by Go opens in Rust, and Rust's
   store opens in Go (on copies), with identical accepted and rejected tokens.

**Exit gate:** wire corpus 100% green; X1 green; authz store cross-read green.

---

### M3: Catalog publication and read-only host tools

**Closes:** 1.2, 2.3 (read-only part). **Depends on:** M2.

**Scope:** one descriptor source generated from the pinned contracts and
schemas, which drives Rust validation, MCP publication, and parity snapshots;
`tools/list` for every mode × provider-set cell; catalog revision
computation; read-only tools (`get_host_info`, inventory and list tools, host
file inspection, probes, capacity and heartbeat projections).

**E2E validations**

1. **Catalog matrix (T1):** for each cell of §4, compare the authenticated
   `tools/list` by name set, then per tool: title, description, input and
   output schema (canonical), effect, approval, idempotency, resource edges,
   `resourceCost`, and prefixed names. **Also compare the catalog revision
   hash.** If the revision differs, the hashing input differs, and Platform
   would treat the catalog as changed.
2. **Descriptor determinism:** regenerate twice and diff; a changed pinned
   contract with no manifest update fails.
3. **Read-only calls (T1):** every read-only tool with valid, invalid, and
   edge-case arguments against shim fixtures (empty inventory, many
   instances, stopped instances, malformed `incus` JSON, shim timeout).
   Compare results and typed errors. X2 holds: the shim trace contains only
   read verbs.
4. **Real host (T2):** `get_host_info {}`, inventory, and capacity against the
   twin sandboxes on Ubuntu x64 and arm64 and WSL2. Compare field sets and the
   value types of host-dependent fields; compare stable fields (OS, kernel,
   distro, WSL classification) exactly.
5. **Default mutation denial:** every mutating tool in standalone mode with
   the gate closed gets an identical typed denial with an empty trace
   (preview of M4; cheap and high-value).

**Exit gate:** every catalog cell is identical; read-only scenarios green; X2
and X5 green.

**Status:** implemented; the `m3` gate passes. See
[evidence/m3/README.md](../../../../evidence/m3/README.md). Scope changes, each
recorded there:

- Catalog cells are the four Go publishes without installed providers
  (standalone, standalone with the mutation gate open, platform, prefixed
  names). Provider cells stay the owned inventory gap for M7.
- Read-only tools in M3 are those that need neither resource binding nor
  workload admission: `get_capability_catalog`, `get_host_info`,
  `get_host_capacity`, `list_vms`, `detect_host_platform`. Resource-bound
  reads (`get_vm_info` and every tool with a declared resource argument) need
  M4 binding; `normal`-class reads (`inspect_host_file`,
  `probe_http_endpoint`, ...) are refused by Go's admission when workload
  enforcement is unverified, so they arrive with M4 admission; domain reads
  (Kubernetes, PostgreSQL, OCI, LLM, recipes, plans, operations) arrive with
  their domains. Until then each fails closed with a typed `not_implemented`
  capability error; `tools/list` is unaffected.
- Durable invocation evidence (`capability_invocations`) needs the
  schema-derived redaction of M5, and reservations need M4 admission. M3
  scenarios compare results, typed errors and command traces; the X2
  scenarios also check that rejected calls write no rows on either side.
- Real-host runs (T2: Ubuntu x64/arm64, WSL2) are not available in this
  environment; `get_host_info` and `detect_host_platform` are compared live
  on the CI host only.

---

### M4: Admission, resource identity, host resource control, tasks

**Closes:** 2.3 (admission), part of 3.2. **Depends on:** M3.

**Scope:** canonical resource URIs and kinds (`vm:` versus `container:`),
tenant scope, the mutation and approval gates, the storage-quota
enforceability admission (ADR 0010), the host resource coordinator
(normal/heavy/queued limits, min-memory and min-disk, fail-closed policy), the
reservation lease, the task registry, the `input_required` round trip, and
cancellation.

**E2E validations (T1)**

1. **Admission matrix:** every mutating tool × {gate closed, approval
   missing, wrong runtime kind, foreign tenant, unknown target, malformed
   URI, stale catalog revision, quota unenforceable}. The typed error must be
   identical, and X2 must hold with an empty effect trace.
2. **Coordinator saturation:** block shims on a FIFO so N calls hold slots,
   then issue N+k calls. Compare which calls queue, which get rejected, the
   error payloads, and the order in which slots are released. Set capacity
   env vars to small values so the test finishes in seconds.
3. **Task lifecycle:** the long-running call → `tasks/get` polling → terminal
   sequence is identical, including intermediate states and progress payloads.
   The `input_required` round trip matches `TestMCPInputRequiredTaskRoundTripOverHTTP`.
4. **Cancellation:** cancel before start, during a blocked shim, and after
   completion. Compare terminal state and the shim's received signal (the
   shim records SIGTERM/SIGKILL), and check that no orphaned child processes
   remain.
5. **Timeouts:** Go's `test/standalone/timeouts_test.go` expectations hold as
   black-box scenarios.

**Exit gate:** admission matrix fully green; zero orphans; X2 green.

**Status:** implemented; the fresh native `m4` gate passes. All 14 Go
canaries are caught with no waivers, including C12 and C14. The earlier WSL
waivers are historical; the corrected fixtures prove saturation, release and
durable cancellation independently. See
[evidence/m4/README.md](../../../../evidence/m4/README.md) and the
[native validation report](../../../../evidence/local-e2e/native-2026-10-05/README.md).
Scope notes:

- **Admission matrix rows.** Gate closed and stale revision run over all 87
  non-read tools; missing, malformed, foreign-tenant and wrong-kind URIs over
  the 24 tools with a `uri` binding; unknown and mistyped Incus targets over the
  9 Incus-bound ones. Three rows move out of M4. *Approval missing* is
  Platform-owned: the agent has no approval gate of its own, and the Platform
  owns authorization. *Quota unenforceable* (ADR 0010) is checked inside
  `CreateVM`, not in admission, so it arrives with M6 provisioning. Cluster
  and host-service adoption needs the M8 domains and must never reach a real
  cluster. Where a tool binds several resource types, Go reports the error of
  the last type tried; Rust matches.
- **D12.** A task-aware call refused at binding or admission still gets a
  task, as in Go, but Rust writes no `operations` row. The scenarios exempt
  only the Go side (`x2GoGaps`), and the
  `refuse-before-operation-record` contract suite plus canaries prove the
  Rust behaviour.
- **Coordinator queueing.** Go's queued class (`AcquireClass`, `MaxQueued`)
  is not reachable from tool admission. Normal and heavy calls are admitted or
  refused with `host_capacity_saturated`, and the snapshot reports held
  slots under `reservations`. The N+k scenario holds two normal slots on a
  FIFO, refuses the third call twice, admits a control call, and admits again
  after release. `OPUTE_HOST_MAX_NORMAL_OPERATIONS=0` means "use the default"
  on both sides.
- **Cancellation is cooperative** in Go and in Rust. Cancelling before start,
  during a blocked shim, or after completion never signals the child. The
  work runs to completion, its late result is discarded, and the task stays
  `cancelled` (or `completed` when it had already finished). The shims record
  any SIGTERM, SIGINT or SIGHUP, plus pid files left by SIGKILL; both lists are
  empty, and zero orphans remain.
- **Timeouts.** `test/standalone/timeouts_test.go` asserts only harness
  deadlines: ready within 90 s and the process bounded at 3 min. Every parity
  scenario is stricter: ready within 30 s, and an unforced stop.
- **Normal-class reads.** `inspect_host_file` and `probe_http_endpoint` are
  implemented and pass admission like any other normal call. Domain reads
  (LLM, Kubernetes/Helm, PostgreSQL, OCI, recipes, plans, operations),
  `diagnose_bridge`, `discover_service_ingress` and
  `inspect_host_service(_supervisor)` stay `not_implemented` until their
  domain milestones.
- **Native T2 supplement completed (2026-10-05).** Independent disposable
  QEMU clones with real Incus and systemd enforcement pass 104 assertions
  before/after restart and 28 exact structured comparisons. Existing domain
  mutation/adoption gaps remain owned by M8. Historical WSL evidence used
  shims and did not establish real enforcement.

---

### M5: Durable state and schema-derived redaction

**Status:** complete; the fresh native `m5` verifier passes all categories:
495/495 shape rows, 18/18 cross-reads, 200/200 crash seeds, secret and unknown
projection sweeps with zero failures, 6/6 migrations, and D13 4/4. Accepted
workers drain before stores close; D12 refusals leave no operation row, and
D13 separates delivery from fail-closed durable storage redaction. The full
corpus, including declared timing exemptions, is fingerprinted and raw
observations are independently verified. See
[evidence/m5/README.md](../../../../evidence/m5/README.md) and the
[native validation report](../../../../evidence/local-e2e/native-2026-10-05/README.md).

---

### M6: Recipes and the single plan executor

**Status:** accepted as passed by explicit owner instruction for the native
validation goal. The fresh provenance-bound `m6` gate also passes: 102/102
Go/Go cases at 20 repetitions, 102/102 Go/Rust cases at five repetitions,
all canaries/contracts/oracles, and M5 evidence. The recipe corpus includes
validation, retry, readiness, compensation, cancellation and restart/reconcile.
The single executor and parent reservation inheritance are implemented;
there is no second workflow runner. Native fixture corrections changed no
M6 runtime implementation. This acceptance does not authorize cutover or
claim subsequent provider/domain mutations. See
[evidence/m6/README.md](../../../../evidence/m6/README.md).

**Closes:** 4.2. **Depends on:** M5. **Can run in parallel with M7.**

**Scope:** recipe schema validation, interpolation, canonical hashing, plan
graph extraction, assertions and readiness, bounded retry, compensation,
recovery and reconcile, the `recipe validate|apply|status` CLI, and the
`host_recipe_run` / `plan_run` MCP paths.

**E2E validations (T1)**

1. **Recipe corpus:** every recipe in `plugins/*/recipes/**`,
   `test/fixtures/**`, and the private site-deploy recipe *shape* (a
   synthetic equivalent without credentials). Compare the validate outcome
   and **canonical hash** byte-for-byte.
2. **Invalid corpus:** generated mutations of each valid recipe (bad binding,
   unknown node, cycle, wrong schema version, stale catalog revision,
   duplicate IDs, and type errors in interpolation) must produce identical
   typed errors and pass X2.
3. **Execution traces:** for each executable recipe with shims, compare the
   **ordered node state transition log** and the shim trace. Include fault
   scripts: fail node *k* once (the retry succeeds), fail permanently (the
   compensation order must match), readiness never true (the timeout must
   match), and cancel mid-node.
4. **Restart mid-plan:** kill during node *k*, restart, and run reconcile.
   The resume, compensate, or stop decision and the final durable state must
   match.
5. **Structural check:** a static test fails if any provider path creates
   plan execution outside the single executor (mirrors Go's architecture
   tests).

**Exit gate:** hash and trace parity across the whole corpus; the restart
corpus is green.

---

### M7: Provider lifecycle with unchanged Go providers

**Closes:** 3.1, 3.2. **Depends on:** M5. **Can run in parallel with M6.**

**Scope:** manifest, schema, and dependency validation; install; candidate →
active → draining generations; generation-bound admission; callback routing
(`provider_host_service`, resource delegation); task bridge; readiness;
restore; forced and normal teardown; bounded, idempotent, reverse-order
disposal. The Rust core hosts the **pinned Go provider executables
unchanged**. That keeps the provider process boundary identical, and it means
M7 tests only the core's side of the boundary.

**E2E validations (T1)**

1. **Fake provider misbehavior matrix:** bad manifest, schema drift,
   dependency missing, readiness slow, fails, or flaps, crash during
   activation, catalog publication failure, unauthorized callback, callback
   using a stale generation. Compare the reported candidate state, the
   unchanged prior active catalog and revision, and the error payloads.
2. **In-flight replacement:** start a long task on generation *g1* (a
   FIFO-blocked shim), activate *g2*, finish the task, and assert that it
   completed on *g1*. New calls get *g2*'s revision, and *g1* drains and then
   disposes. The generation and revision sequence must be identical to Go.
3. **Disposal order:** a provider stack with dependencies is torn down in
   reverse order under both a normal and a forced teardown. Repeated teardown
   is idempotent. Check the process tree for zero leftover provider
   processes.
4. **Real Go providers:** each provider with shimmed externals goes through
   install → activate → provider tool call → teardown. The catalog cell for
   that provider set must match M3's capture exactly.
5. **Restart:** restart with active providers, then compare restored
   generations, catalog revision, and provider process relaunch behavior.

**Exit gate:** lifecycle matrix green for the fake provider and for all five
real providers; no orphaned provider processes.

D14 generalizes M7's generation-scoped service mounts into the one service
context for built-in and external providers. M7's lifecycle tools are revised
onto the seam with those of M1–M6, before M8 starts.

**Status (2026-10-12): passed.** D15 removes ollama from the gate; hostos
parity is Go's own install refusal. D16-D18 are applied. The closing cycle
[`native-2026-10-12-r8`](../../../../evidence/local-e2e/native-2026-10-12-r8/validation.json)
passes Go/Go and Go/Rust 177/177, M5 shape 870/870 and gates m0-m6. No M1-M7
inventory gap remains ([`evidence/m7/README.md`](../../../../evidence/m7/README.md)).

---

### M8: Mutating domain operations, one domain at a time

**Closes:** 4.1. **Depends on:** M4–M7 and the D14 seam revision (task 7.1),
which must report no seam gap before M8 starts. That seam gate opened on
2026-10-11: the verifier reports no gap and gates m0–m6 pass
([`evidence/seam/README.md`](../../../../evidence/seam/README.md)). M8's other
entry conditions (the M7 exit gate and the owner decisions on `hostos` and
`ollama`) are unchanged.

Go `internal/domain` is about 18k lines across eight domains, so M8 is split
into sub-milestones that each ship independently behind the same gates.
Under D14, each domain's operations are ported as built-in providers of
three-role services, not as a name-switch dispatch table:

| Sub | Domain | Notable surfaces | T2 sandbox needs |
| --- | --- | --- | --- |
| 8a | host | files, services and systemd, exec, archives and artifacts, firewall, agent installation, public MCP / quick tunnel, WSL compact and lifecycle, Incus uninstall | systemd VM; WSL2 runner |
| 8b | incus | VM and container launch, lifecycle, images, stack, root disk, storage quota, static IP, ownership modes | nested Incus |
| 8c | kubernetes / cluster | k3s membership, helm install and template, exec, secrets, guest storage, exposure, cluster agent relay | k3s in sandbox |
| 8d | oci | build and push (podman/buildah), registry, registry storage, build-context staging | podman + local registry |
| 8e | postgres / sqlite | platform and standalone Postgres, relay, storage, SQL connector, SQLite database provisioning | Postgres container |
| 8f | llm / serving | Ollama, llama-server build and prerequisites, relay and gateway, serving assignment and ingress | CPU-only model stub |

**8a status (2026-10-13): exit gate met.** Evidence:
[`evidence/m8a/README.md`](../../../../evidence/m8a/README.md). The m8a gate
passes, and gates m0–m6 still pass:

- T1 Go/Rust ×5 is 256/256 and Go/Go ×20 is 256/256.
- T2 is 14/14 in both twin suites (Go/Go ×20, Go/Rust ×5). It covers effect,
  cleanup and the M4 no-unauthorized-effect rerun.
- The seam verifier reports no gap, and its dispatch canary is red.

The three WSL tools remain `unverified` at T2: they need a WSL2 runner, and
the gap is owned by M8a. `exec_command` and `run_instance_command` at T2 are
owned by M8b. The cutover gate fails, as expected, on the remaining owned
gaps.

**8b status (2026-10-16): exit gate met.** Evidence:
[`evidence/m8b/README.md`](../../../../evidence/m8b/README.md). The m8b gate
passes, and gates m0–m6 and m8a still pass:

- T1 Go/Rust ×5 is 276/276 and Go/Go ×20 is 276/276.
- T2 is 19/19 in both twin suites (Go/Go ×20, Go/Rust ×5). The five incus
  scenarios run against a nested Incus inside each twin and include the M4
  no-unauthorized-effect rerun. `exec_command` and `run_instance_command` are
  covered there.
- The Go `test/live` oracle holds Rust to Go's own outcome. At `ace7013d`,
  Go itself fails `TestLiveVMCreateListDelete`, because its go-sdk client
  declares no tasks extension, and it skips the reset test.
- The seam verifier reports no gap, and its dispatch canary is red.

D21 publishes `reset_virtualization_stack` and `hostGpuLibs`. The cutover gate
fails, as expected, on the remaining owned gaps.

**8c status (2026-10-17): exit gate met.** Evidence:
[`evidence/m8c/README.md`](../../../../evidence/m8c/README.md). The m8c gate
passes, and gates m0–m6, m8a and m8b still pass:

- T1 Go/Rust ×5 is 287/287 and Go/Go ×20 is 287/287. The 11 cluster-domain
  scenarios run against the pinned Go k3s provider.
- T2 is 24/24 in both twin suites (Go/Go ×20, Go/Rust ×5). The five cluster
  scenarios run against a real single-node k3s, a registry and helm in each
  twin. They cover the agent install against a harness-owned platform stub,
  and the M4 no-unauthorized-effect rerun.
- The seam verifier reports no gap, and its dispatch canary is red.

D22 publishes nine neutral cluster tool names. No M8c inventory gap remains,
and the six cluster environment reads are covered. The cutover gate fails, as
expected, on the remaining owned gaps.

**8d status (2026-10-18): exit gate met.** Evidence:
[`evidence/m8d/README.md`](../../../../evidence/m8d/README.md). The m8d gate
passes, and gates m0–m6, m8a, m8b and m8c still pass:

- T1 Go/Rust ×5 is 305/305 and Go/Go ×20 is 305/305. All 18 oci-domain
  scenarios pass in both suites.
- T2 is 27/27 in both twin suites (Go/Go ×20, Go/Rust ×5). The three OCI
  scenarios run real rootless podman and buildah in each twin. They build
  `FROM scratch` and push only to the registry `install_oci_registry`
  deploys in the twin's k3s. They cover storage policy and cleanup, and the
  M4 no-unauthorized-effect rerun.
- The seam verifier reports no gap, and its dispatch canary is red.

D23 publishes neutral values for the `builder` and `runtime` selectors; the
tool names stay Go's. No M8d inventory gap remains: the `podman` and `buildah`
effect tiers are `T2-sandbox`. The cutover gate fails, as expected, on the
remaining owned gaps.

**8e status (2026-10-20): exit gate met.** Evidence:
[`evidence/m8e/README.md`](../../../../evidence/m8e/README.md). The m8e gate
passes, and gates m0–m6 and m8a–m8d still pass:

- T1 Go/Rust ×5 is 314/314 and Go/Go ×20 is 314/314. All 9 postgres-domain
  scenarios pass in both suites.
- T2 is 30/30 in both twin suites (Go/Go ×20, Go/Rust ×5). The PostgreSQL
  golden runs the pinned CloudNativePG operator with Go's operand image
  preloaded by digest. Its scenario reconciles the service from nothing,
  keeps a harness-written row across a second reconcile, carries bytes
  through the SQL connector and the token-line relay, releases the relay
  only with its token, and removes the service retaining, then deleting.
  SQLite runs on the base golden, and the M4 no-unauthorized-effect rerun
  covers every postgres call M4 refuses.
- The seam verifier reports no gap, and its dispatch canary is red.

The tool names stay Go's. Go's standalone tools (`install_postgresql`,
`run_sql`, `delete_postgresql`) declare no resource binding, so they only
refuse; Rust refuses identically and the T2 inventory lists them inert.
D24 publishes the relay token `writeOnly`; the secret sweep covers it on
Rust. The `OPUTE_HOST_AGENT_RELAY_DIR` and `OPUTE_HOST_AGENT_SQLITE_ROOT`
gaps are closed (17 gaps, none unowned). The cutover gate fails, as
expected, on the remaining owned gaps.

**8f status (2026-10-22): exit gate met.** Evidence:
[`evidence/m8f/README.md`](../../../../evidence/m8f/README.md). The m8f gate
passes, and gates m0–m6 and m8a–m8e still pass:

- T1 Go/Rust ×5 is 327/327 and Go/Go ×20 is 327/327. All 13 llm- and
  serving-domain scenarios pass in both suites; a route stub answers the
  runtimes' HTTP APIs and records Go's requests.
- T2 is 34/34 in both twin suites (Go/Go ×20, Go/Rust ×5). A CPU-only model
  stub serves as `ollama`, `llama-server` and `nvidia-smi` under real
  `systemd --user` units; the relay and an OpenAI probe through it run on
  the twin's loopback, and a serving assignment runs a real transient unit.
  The M4 no-unauthorized-effect rerun covers every llm and serving call M4
  refuses.
- The seam verifier reports no gap, and its dispatch canary is red.

The tool names and runtime selector values stay Go's. Go's cluster proxy
tools declare no resource binding, so they only refuse; Rust refuses
identically and the T2 inventory lists them inert. Go does not mark the
llm relay's and cluster proxy's tokens `writeOnly`; Rust matches, and the
finding is recorded for the owner without a decision. No M8 gap remains (4
gaps, none unowned: three WSL tools pending a WSL2 runner, and M10
distribution). The cutover gate fails, as expected, on the remaining owned
gaps.

**E2E validations per sub-milestone**

1. **Shim-trace parity (T1):** for every tool in the domain, run success,
   typed-failure, and partial-failure scripts. The argv trace must be
   identical, including order, flags, and stdin hash, and results must be
   identical.
2. **Effect parity (T2):** twin sandboxes from one snapshot. Run the same call
   sequence (create → mutate → read → delete), then diff the **external
   state**: `incus list/config show --format json`, systemd unit files and
   `systemctl show`, file trees (path, mode, owner, sha256), k8s objects
   (`kubectl get -o json` with typed masks), and the registry catalog.
3. **Cleanup parity (T2):** after teardown, each sandbox's diff against the
   golden snapshot is empty, or identical for Go and Rust where Go knowingly
   leaves residue, which the inventory must record.
4. **No unauthorized effects:** for the domain, every admission-rejected call
   from M4 is re-run in T2 and the sandbox diff stays empty.
5. **Go oracle:** for 8b, `test/live` `TestLiveVMCreateListDelete`,
   `TestLiveGetHostInfoIncus`, and `TestLiveResetIncusStackDeleteReconcileAndVerify`
   pass against Rust in the sandbox.

**Exit gate per domain:** T1 and T2 parity green; the seam verifier reports
no gap in the domain (D14); the domain's catalog tools move from
`unverified` to `pass` in the manifest.

---

### M9: Provider executables in Rust (optional, per provider)

**Status (2026-11-03): done for hostos, cloudflare, tailscale and k3s (D26);
ollama stays the Go reference and leaves the release set (D15).** Each port
is a Rust executable with Go's name, flags, env, wire and errors, on the D14
seam, in the host-agent crate's library
([`port-provider-executables`](../2026-11-28-port-provider-executables/tasks.md)). The
release set builds with cargo and zig only: no Go toolchain, no Go tree.
Evidence in [`evidence/m9`](../../../../evidence/m9/README.md):
- every suite the gates re-derive, rerun on the final Rust core;
- per provider: its wire corpus equal to Go's, the provider-real swap
  under one Rust core, and for k3s the T2 swap;
- the release rebuilt byte for byte, and the dist journeys pass.

Gates m0–m6, m8a–m8f, m10, m12a, m12b, d25, m9 and m9-<provider> pass,
the seam verifier reports no gap, and cutover fails only on its owned gaps
and the M13 evidence. The soak's growth check now skips restart windows
(owner decision, 2026-11-03). No Go
test drives a provider executable, so the wire corpora and the ported unit
tests stand in for black-box tests. Owned gaps: live Cloudflare and
Tailscale accounts, T2 for the tunnel providers and hostos (no T2 scenario
starts them), and cancellation propagation into provider callbacks.

**Closes:** 3.3 where a port is chosen. **Depends on:** M7, and M8 for the
domains a provider uses.

Providers are separate processes behind a versioned contract, so the Go
provider executables can keep running under a Rust core. Porting a provider
is **not required** for the core cutover, and the decision to port one is
made per provider (see §6). If one is ported, do it in ascending risk order:
`hostos` → `ollama` → `cloudflare` → `tailscale` → `k3s`. A ported provider
declares its Service Definition and consumers in the descriptor source (D14).

**E2E validations:** under the *same Rust core*, swap the Go provider binary
for the Rust provider binary and compare the provider-boundary MCP traffic
(provider `tools/list`, calls, callbacks, events), shim traces, and T2 effects.
Also run the provider's own Go tests that drive the binary, such as
Tailscale's `mcp_wire_test.go` and `operator_drive_test.go` patterns, as black
boxes.

---

### M10: Packaging, installer, npm launcher, site

**Closes:** 5.1, 5.2. **Depends on:** M8 (M9 is optional).

**Status (2026-10-24): Linux targets passed; Windows, WSL2 and the arm64
runtime are owned gaps.** The m10 gate passes, and gates m0–m6 and m8a–m8f
still pass
([`evidence/m10/README.md`](../../../../evidence/m10/README.md)).

- **Release set:** the Rust release set (`make artifacts`) has Go's names,
  `gzip -9`, `SHA256SUMS` order and version output. The x64 binary has a
  glibc 2.34 floor. Every binary reproduces byte for byte.
- **Clean machines:** on Ubuntu 24.04 and Debian 12 twins, both release
  sets install from a local base, run under systemd, answer a read-only
  first call, stop and uninstall with no diff against Go. Go → Rust → Go
  keeps the explicit identity and token.
- **npm launcher:** the pinned launcher, packed locally, passes its own
  suite, the readonly canary and the download, checksum-mismatch, lock and
  unsupported-platform journeys against both sets.
- **Site:** Go's `check-site` passes on the committed site. The Rust
  preview site equals Go's byte for byte once the declared D19–D24 renames
  are reversed; the four remaining files are reviewed manifest items.
- **Release policy finding:** Go's release policy refuses to publish the
  Rust catalog under the stable `0.2.3` package. That is a release decision
  for 5.2 and the cutover.
- **Owned gaps:** the Windows artifacts, WSL2 install, the three WSL tools'
  T2 effects and the arm64 clean-machine install need runners this
  environment lacks.

**Scope:** release artifact names, gzip, and `SHA256SUMS`; systemd units
(`opute-host-agent.service`, `opute-bootstrap-mcp.service`) and sudoers;
installer; the npm launcher's download → verify → marker → spawn path; schema
export; generated site docs and catalog.

**E2E validations (T3)**

1. **Artifact contract:** the Rust release set has the same file names, the
   same compression, and a `SHA256SUMS` that verifies. `--version` and
   `-version` print the same format.
2. **Clean-machine install matrix:** Ubuntu LTS x64 and arm64, Debian, WSL2.
   Install from a locally served release base
   (`OPUTE_HOST_AGENT_RELEASE_BASE_URL`), start through systemd, run a
   read-only first call, stop, uninstall. Compare the unit status, installed
   paths and modes, and journal lines against Go on a twin VM.
3. **Upgrade and downgrade on the same identity:** Go → Rust → Go with state
   preserved (depends on the M5 recommendation). The explicit ID and token
   survive, and nothing is re-enrolled.
4. **npm launcher:** `index.test.js`, `local-npm-readonly-canary`, and the
   published-readonly-canary run against a locally packed tarball that points
   at the Rust artifacts. Also test a corrupted archive (checksum mismatch
   rejected), a concurrent-download lock, and the unsupported-platform message.
5. **Site:** `check-site` equivalents (catalog capture → generated docs →
   release-boundary and parity checks). The generated docs from the Rust
   catalog match Go's byte-for-byte, or the difference is a reviewed manifest
   item.

**Exit gate:** clean-machine journeys green on every platform; the upgrade
and downgrade round trip is green.

---

### M11: Real clients and Platform integration

**Closes:** 5.3. **Depends on:** M10.

**E2E validations (T3, staging only)**

1. A dedicated Rust validation identity (never a production ID) is enrolled
   in staging Platform. Registration, routing to the exact
   `OPUTE_REMOTE_AGENT_ID`, and authorization rejection for a foreign tenant
   are verified.
2. A scripted Platform-driven journey covers discover → list → read-only call
   → approved mutation in the sandbox → task polling → durable evidence.
   Compare task correlation IDs end to end.
3. **Semantic separation:** the Host Agent response never asserts request
   satisfaction (mirrors `TestHostAgentNeverAssertsSatisfaction`), and
   Platform-side records attribute the semantic outcome to Platform.
4. **Client first-success:** `codex exec` over WSL2 (mirrors
   `TestCodexWSLNonInteractiveE2E`), and each client's first success through
   a Platform-routed connection. Local first success against a standalone
   agent (a 2026-07-28 client, the legacy client, `pkg/hostagentclient` and
   the documented IDE configuration, from a clean connection using only the
   published tutorial steps) is covered by e2e-1 journey 3 and is no longer
   part of this item.

**Exit gate:** all journeys green in staging, with evidence bound to the
artifact hashes from M10.

---

### M12: State conversion, soak, and cutover rehearsal

**Closes:** 4.4, 6.1, 6.2. **Depends on:** M11.

**Status (2026-11-01): partial (M12a, M12b); M11 is the open dependency.**
Only the items that need no staging Platform ran
([`evidence/m12a/README.md`](../../../../evidence/m12a/README.md),
[`evidence/m12b/README.md`](../../../../evidence/m12b/README.md)). The m12a
gate is the m10 gate plus the rehearsals, with every suite rerun against the
rebuilt release artifact. The m12b gate is the m12a gate plus the soak.

- **Store inventory (1):** the pinned Go tree is unchanged; the inventory is
  recaptured with a cutover surface.
- **Conversion (2):** none is needed. Rust starts on Go's stopped state as
  is, and its answers equal Go's own restart on a copy (as M5 cross-read
  found). The rehearsal state is representative, not copied from a real
  host.
- **Forward and rollback (3, 4):** on checksummed copies of Go state stopped
  with a task in flight, Rust's answers before and after a restart equal Go's
  restart and the Go control; Go rolled back onto Rust's copy reports every
  task, Rust-era work included, with the status Rust last reported. The
  snapshot is never written. The exact agent ID is kept.
- **Writer lock (4):** not built. The pinned Go agent takes no lock on its
  state directory, and both implementations let a second agent start on it.
  Refusing it would be new policy, so it is an owned gap that needs its own
  OpenSpec change and owner decision. The rehearsal keeps one writer by
  procedure: an agent is stopped before the next starts.
- **In-flight drill (6):** at SIGINT both implementations stop accepting,
  finish an in-flight call, persist a running task as cancelled ("The Host
  Agent shut down before the task completed."), wait for it and exit 0. The
  drill found that Rust dropped the in-flight call; it now shuts down as Go's
  `http.Server.Shutdown` does. A task still in resource binding differs only
  as D12 declares: Go restores it cancelled, Rust keeps nothing durable for
  it.
- **Soak (5, M12b):** 15 minutes, a Go and a Rust twin from one golden under
  one seeded mixed workload: read-only calls, file and SQLite mutations,
  input-required tasks, plans, k3s provider reloads, and a restart every
  minute, alternating SIGTERM and SIGKILL. Outcome classes match Go's on all
  900 iterations. Latency and RSS, FD and thread growth stay within
  thresholds declared from a Go/Go shakedown and committed before the soak.
  Neither side logs a journal error, and the final durable state is equal
  after the declared masks. One round was retired because the down-sample
  check counted restart windows.
- **Owned gaps:** M11; the
  Windows, WSL2 and arm64 runtime gaps of M10; the M13 cutover evidence; the
  stable 0.2.3 publish decision.

**E2E validations (T4, on isolated copies only)**

1. **Store inventory at the selected Go revision.** If Go moved on, rebase the
   manifest first and rerun the affected milestones.
2. **Converter dry run** on checksummed read-only copies of representative
   real state (including in-flight and failed operations). Reconcile counts,
   identities, hashes, terminal and pending states, revisions, file modes,
   and redaction. Any ambiguous record blocks the rehearsal.
3. **Forward rehearsal:** stop Go → snapshot → convert → start Rust → query
   over MCP → restart → query again. Results must be identical to Go's
   pre-stop answers.
4. **Rollback rehearsal:** stop Rust → restore or convert back → start Go.
   Rust-era accepted operations are preserved, or rollback refuses and halts.
   There is never a silent drop. Two writers on one state directory must be
   prevented, which means the lock is tested.
5. **Soak:** 15 minutes in twin sandboxes (owner decision, 2026-11-01:
   the earlier 72-hour figure is dropped) under a synthetic mixed
   workload (read-only, mutations, plans, provider replacement, periodic
   restarts). Compare error rates, latency percentiles, RSS and FD growth,
   and final state parity.
6. **In-flight policy drill:** cut over with long tasks running and verify
   the documented drain or refuse behavior.

**Exit gate:** full-manifest `make parity-verify` green, with no `unverified`
items except ones the owners explicitly scope out through a separate
OpenSpec change.

---

### M13: Cutover decision, then retirement as a separate decision

**Closes:** 6.3, and later 6.4. Since D27 the cutover evidence is
spec-based: the Rust-only contract suites, the E2E journey gates e2e-1 to
e2e-5 (each names the spec requirements it proves), and the state-conversion
and rollback evidence. The Host Agent, Platform, release, and deployment
owners review that evidence. Production selection happens
through the normal rollout path, with Go kept as the rollback candidate
throughout the agreed window. Go retirement, and ownership of releases and the
website, are later decisions that need their own evidence.

*Status (2026-11-10):* D28 fixes the evidence and the window (14 days).
One release candidate, `rust-0.3.0-rc1`, carries every gate and receipt
(entry m13b below). `make cutover-readiness` passes with only Q4, Q18,
e2e-5 and WSL2 not passed. The review packet is
[cutover-review-packet.md](cutover-review-packet.md); the owners' review
(6.3) has not happened.

### E2E journeys on the dev VM (after D27)

The spec-based evidence M13 now requires. Harness, rules and resource lease:
[evidence/e2e/README.md](../../../../evidence/e2e/README.md).

- **e2e-0 (done, 2026-11-05).** The dev VM is one qemu/KVM VM run as the
  user (8 vCPU, 16 GiB, 100 GiB), a new overlay on the pinned
  `golden-incus`. It holds Incus with pool and project `opute-e2e` and
  bridge `opute-e2e0`, and the Rust agent installed production-style:
  Go's recorded system unit and sudoers, plus an env file with the test
  identity and token. It is built by `make e2e-devvm-build` (about 90 s)
  and reset by `devvm.py restore`. The dev-vm lease is shared with the T2
  twins. The journey runner and `evidence/e2e/verify.py` pass gate e2e-0
  on run `e2e-0-r3`:
  - the no-op and declared-effect journeys pass;
  - the undeclared-effect, broken-pass and schema-violation journeys fail
    as expected;
  - restore returns the baseline.

  Runs r1 and r2 are retired under `.parity/retired/` for two harness
  defects in the state document:
  - r1: the agent's own instance root was not excluded;
  - r2: the order of Incus's nft chains varies per boot.
- **e2e-1 (done, 2026-11-05): install, clients, operate.** Eight journeys
  on the dev VM pass gate e2e-1 on run `e2e-1-r4`, and e2e-0 is rerun as
  `e2e-0-r4` with a step-kinds self-check. The journeys:
  1. the system unit;
  2. the user unit and the npm launcher, packed locally and never published;
  3. tutorial first success with four scripted clients: 2026-07-28, legacy,
     `pkg/hostagentclient` and the documented VS Code configuration;
  4. auth;
  5. admission;
  6. two prefixed agents and the D25 writer lock;
  7. restart under SIGTERM and SIGKILL with a plan in flight;
  8. migration of a Go v0.2.4 install to Rust, then an upgrade to a newer
     local build.

  The runner gains `http`, `copy` and `restore` steps, captured values and
  secrets kept out of every record, and an `openQuestion` that records a
  requirement as unverified instead of guessing. Findings:
  - **Unverified, owner questions.** Q1 (the auth refusal body and header),
    Q3 (the admission error fields), Q5 (a run's status after a restart:
    Rust serves `unknown`) and Q14 (`HOST_MCP_BIND_HOST=0.0.0.0` opens a
    dual-stack `*:3014`).
  - **Q15, proposed:** [reclaim-orphaned-plan-run-reservations](../2026-11-28-reclaim-orphaned-plan-run-reservations/proposal.md).
    After a SIGKILL during `run_host_plan`, the run's `heavy` reservation
    survives the restart. Every heavy call, including the resubmission, is
    then refused with `host_capacity_saturated` until the reservation expires
    15 minutes later. Classified as an unclear spec, not a Rust defect:
    - `plan-reservation-inheritance` reclaims through a restored task
      snapshot, but a plan's task is persisted only on failure or resume,
      in Go v0.2.4 as in Rust;
    - its scenario's precondition therefore never occurs for a plan;
    - M6's `restart-mid-plan-reconcile` masked the leak with 64 heavy slots.
  - **Doc gaps, not broken docs.** The published docs have no
    system-install page; a production install goes through Platform's
    Connect Remote Host flow. The tutorial is read-only and documents no
    mutation. The website changes owner only at cutover.
  - **Retired runs** (causes under `.parity/retired/`; the setup's run id
    `e2e-1-r1` was the first):
    - r1: four harness defects;
    - r2: merged with PR 31, but journey 7 filed the refused resubmission
      under Q5, which asks about status, not admission;
    - r3: journey 7 assumed `run_host_plan` with the Tasks extension
      becomes an MCP task, but it is a lifecycle tool.

    Dev VM build 3 used the stale v0.2.3 Go set; `devvm.py` now refuses any
    set other than the published v0.2.4 sums.
- **e2e-3a (done, 2026-11-07): HA k3s through the Rust agent alone.** Four
  journeys pass gate e2e-3a on run `e2e-3a-r5`. Each starts from the snapshot
  and builds its own cluster through typed calls only. Host A is the system
  agent with the Rust k3s provider 1.0.2 (`opute-provider-k3s-linux-x64`,
  sha256 `852e352f…`, from the release). Host B is a transient second Rust
  agent with its own provider, so a join is sealed by A's provider to B's
  receiver key and unsealed by B's. The cluster is three Incus server
  containers running K3s v1.31.8+k3s1 with embedded etcd.
  1. **Build** (207 s): `provision_vm`, `provision` with clusterInit,
     `prepare-ha`, then for two servers `get-join-receiver-key`,
     `prepare-join`, `redeem-join` and `join-node`. Result: 3 Ready servers,
     3 etcd members, availability class `control-plane-write-continuity`. The
     K3s join token is in no record, no agent state and no agent or provider
     journal.
  2. **Workload** (226 s): a Helm chart through `install_cluster_package`,
     `put_cluster_secret`, an exec in a pod, `list_services`, and HTTP 200 on
     NodePort 30080 from every server.
  3. **Lose one server** (300 s): `stop_vm` on one server. 2 of 3 nodes stay
     Ready, and a typed ConfigMap write and read succeed. The service answers
     10 consecutive rounds on both survivors within 10 s. After `start_vm`
     the server is Ready and an etcd member again. This reproduces the Use
     cases page's HA claim with Rust, so the page needs no correction.
  4. **Quorum and removal** (416 s): with two servers stopped, a typed write
     and the status read fail closed. `recover-quorum` restores a
     single-member etcd and keeps earlier data. `remove` and `delete_vm`
     leave no cluster and no guest, and nothing remains after cleanup.

  Findings:
  - **Q17, proposed:** [k3s-quorum-recovery-retirement](../2026-11-28-k3s-quorum-recovery-retirement/proposal.md).
    Once the stopped servers are NotReady after recovery, `remove-node`
    refuses to retire them ("1 ready of 2"). Right after recovery it would
    retire them on stale Ready conditions. Recorded as unverified.
  - **Q16, proposed:** [incus-project-selection](../2026-11-28-incus-project-selection/proposal.md).
    The agent launches in the `incus` client's current project but reads
    instance state in `default`. With another current project,
    `provision_vm` fails. The journeys put their guests in `default`.
  - **Owned gaps, not added here:**
    - `list_secret_keys`: the goal's journey 2 check ("shows the key")
      cannot pass. The tool is registered unported in
      `evidence/seam/final/report.json` and fails closed with
      `not_implemented`, as the capability-seam spec requires. The journey
      asserts that refusal and reads the key back through
      `exec_cluster_command`. Go v0.2.4 has no handler either, so
      implementing it adds a capability: Q18, proposal
      [implement-list-secret-keys](../2026-11-28-implement-list-secret-keys/proposal.md).
    - No typed operation creates a stable HA endpoint.
      `ensure-ha-endpoint` only probes a caller's endpoint against the
      host's certificate roots. Journey 1 records it failing closed with
      `UnknownIssuer` against a server's own K3s API. The page's test record
      also had no endpoint. Q19, proposal
      [typed-ha-endpoint](../2026-11-28-typed-ha-endpoint/proposal.md).
    - `install_cluster_package` takes no chart version, so the chart is
      unpinned (podinfo 6.17.0 at the run).
  - **The goal's order:** the goal ordered `prepare-ha` and
    `ensure-ha-endpoint` before `provision`. Journey 1 runs them there, and
    both are refused before execution with the typed `resource_binding`
    error (`resource not found: cluster:local:e2e-k1`), as the contract
    spec's typed-target requirement demands. `prepare-ha` then succeeds
    after the first server exists.
  - **Retired runs** (causes under `.parity/retired/`; the setup's run id
    `e2e-3a-r1` was the first): r1 expanded the recipe's `${...}` and
    missed the veth units; r2 changed the recipe bytes the provider pins;
    r3 validated responses against a catalog listed before the provider
    install; r4 (merged with PR 33) skipped the goal's `ensure-ha-endpoint`
    and pre-provision calls, and did not tie the `list_secret_keys` refusal
    to the gap register.
- **e2e-4a (2026-11-07): the remaining Use cases through the Rust agent
  alone.** Ten journeys pass gates e2e-2, e2e-3 and e2e-4 on run
  `e2e-4a-r1` (generator `evidence/e2e/journeys/make_e2e4a.py`). Each
  starts from the snapshot of a VM rebuilt on a release set from this
  branch (`rust-e2e4a-2`), and resolves its tools from the agent's
  `tools/list`. Gaps came from the journeys, not from a catalog sweep
  (`evidence/gaps/e2e-4a.json`).
  - **e2e-2:** host operations (services, commands, tools, artifacts,
    archives, the virtualization stack, bridge diagnosis); Incus through an
    ownership-enforcing second agent (static address, VM, resize, disk
    quota, foreign refusals); a cross-domain plan and recipe, a repeat that
    re-runs the same run, and a cancel mid-plan; OCI build, push to an
    in-cluster registry and a pod pulling by digest, then storage policy
    and cleanup; CloudNativePG with a token-checked relay, and SQLite.
  - **e2e-3:** discovery under the neutral `list_compute_clusters` (no
    provider, empty, healthy, stopped server, provider down, recovered; no
    K3s token in any record or journal); the site built from the published
    source at c9f9e775 and deployed by digest through the opute-site-deploy
    recipe's own nodes, served at `www.e2e.test`, re-run without a change
    and torn down; a fixture OpenAI runtime behind the token-checked
    gateway. A real runtime and weights need downloads and are blocked.
  - **e2e-4:** a Go v0.2.4 install with real history served by Rust on the
    same instance root (counts and ids per table reconcile), Rust-era work,
    and Go reading it back on rollback; SIGTERM with a plan and a task in
    flight, SIGKILL and an in-place upgrade to 0.2.5-e2e with a task in
    flight.

  Findings:
  - **Gap, ported:** `list_operations`, `get_operation`, `cancel_operation`
    (Go `internal/hostmcp/server.go:1422-1468`, `plan_run.go:877`) answered
    `not_implemented`. Ported onto the seam as service `operations`; stage
    `evidence/seam/e2e4a` reports 133 compliant, 17 unported, no gaps.
  - **Rust defect, fixed:** a plan cancelled mid-node ended `unknown`;
    Go keeps a run whose task was cancelled by request `cancelled`.
    Failing-first test `a_plan_cancelled_mid_node_stays_cancelled`.
  - **Proposed, in Go as in Rust (unverified until answered):** Q20 the
    first supervisor call races the user bus; Q21 inputs read but not
    declared (`restart_host_service` serviceName, `provision_container`
    ipv4Address); Q22 a nullable output field fails its own check; Q23
    restarting a system service needs polkit; Q24 a stopped cluster vanishes
    from discovery; Q25 operation rows say `working` or `unknown` where
    `tasks/get` says terminal; Q26 Podman's stderr breaks the storage
    report parse without a user session; Q27 a serving launch reports
    started when `systemd-run --user` failed on a system-unit agent; Q28
    the standalone service domain tools cannot bind their VM.
  - **Owned gaps, not added:** `list_configmap_keys` and `list_secret_keys`
    have no Go handler (Q18).
  - **Outside this repository:** the Use cases page names
    `list_kubernetes_clusters`, Go's published name; Rust lists the neutral
    name (D22), so the page changes at cutover. The opute-site-deploy
    teardown recipe (9cdd932) has mutating nodes without validate blocks,
    which v0.2.4 refuses; the journey's copy adds one.
  - **Admission:** normal work is never admitted beside a running plan,
    and a repeat `run_host_plan` returns while its re-run holds the heavy
    reservation. Journeys wait out `host_capacity_saturated` per
    `retryAfterMs` (runner `retryOn`).
- **e2e-13a (2026-11-08): the owner's decisions of 2026-11-07 (D28)
  applied, and cutover readiness made checkable.** The answers are in the
  contract spec (change `owner-decisions-2026-11-07`, archived), and
  `questions.md` links each one. Every decided fix went through a spec
  delta, a failing-first test and a fix on the seam, one commit each: Q5,
  Q15, Q20, Q21 (with `configure_service_domain`'s `serviceName`, which
  Q28 exposed), Q22, Q23, Q24, Q25, Q26, Q27, Q28, Q14, Q16, Q17, and Q7's
  three ported defects (Cloudflare null arguments, the K3s AES-192 join
  key, the proxy environment in the core HTTP clients). The writer lock
  (D25) is proven again by `e2e4.cutover`: Go and Rust each refuse to start
  on state the other holds.
  - **Journeys:** every assertion was moved out of its question and reruns
    on a release set rebuilt from this branch (`rust-e2e13a`). Gates e2e-1,
    e2e-3a, e2e-3 and e2e-4 pass on run `e2e-13a-r2`, and e2e-2 passes on
    `e2e-13a-r6`, with no open question. `e2e2.incus` now provisions with
    the agent's Incus client switched to another project (Q16).
  - **Retired runs** (causes under `.parity/retired/`):
    - r1: `incus query` refuses `--project`, and the journeys pinned stale
      inputs.
    - r2's e2e-2 journeys: a journey assertion expected `podman`, not the
      neutral `container-engine`.
    - r3: stopped to add the Q16 step.
    - r4 and r5: that step's own output and the client config it left
      behind (harness only).
  - **Contract shims:** the incus shim strips the default project before it
    matches a fixture, and records it.
  - **Readiness:** `make cutover-readiness` reads `evidence/cutover/readiness.json`
    and committed evidence only. It reports each item as passed, unverified
    (with its question) or blocked (with its owner and unblocker). Missing,
    stale or tampered evidence fails the item. Items: gates e2e-0 to e2e-4;
    the contract suites (42/42 scenarios, `contract-suites.json`); seam
    stage `e2e13a` (133 compliant, 17 unported, no gaps, red canary);
    conversion, in-flight, rollback and writer-lock requirements; the
    14-day rollback window and the 0.3.0 first package in the spec; the
    arm64 clean install; every question. Not passed, by decision: Q4
    (open), Q18 and Q19 (deferred), e2e-5 (Platform staging), WSL2 (a
    Windows runner), and Q29, opened during this round (identical tasks
    share a workload unit).
- **Q29 (2026-11-08): one workload unit per task.** The owner chose both
  parts of `workload-unit-per-task`.
  - **What changed:**
    - A `run_host_command` task's unit is named from its task, so two
      identical commands run side by side.
    - A shell-command task runs under its task's cancellation.
    - Its unit is stopped when the cancel arrives.
  - **What the e2e reruns found:**
    - r7: a conditional stop that never ran.
    - r8: host-tool tasks ran on a background context, so the SIGTERM
      restart waited 90 s for systemd's SIGKILL.
    - r9: `systemd-run --pipe` left the readers waiting on the unit, so
      the upgrade waited 90 s.
    - r10: a harness race on `systemctl kill`.
  - **Result:** gate e2e-4 passes on run `e2e-13a-r11`. Each cancelled
    task leaves no process, and the restart and the upgrade stop in under
    a second.
- **Q19 (2026-11-08): typed-ha-endpoint.** The owner chose Incus bridge DNS,
  off unless `OPUTE_K3S_CLUSTER_ENDPOINT=enabled`, and a record with a
  `caBundleRef`.
  - **What changed:** the K3s provider gained
    `ensure-cluster-endpoint` and `remove-cluster-endpoint`, published
    only when enabled. Membership hooks keep resolution on the Ready
    servers. `ensure-ha-endpoint` verifies with the CA reference.
  - **What the e2e runs found:**
    - r13: eth0 attached as a bridged NIC was not recognised.
    - r15: a stale Ready condition let the rollout move on before a server
      served the name. A server now counts once a TLS handshake for the
      hostname succeeds.
    - r14: two harness defects.
    - r12, r16, r17 and r18: GitHub download 504s.
  - **Result:** gate e2e-3a passes on run `e2e-13a-r19`, with the new
    journey `e2e3a.endpoint`.
- **m13b (2026-11-10): one release candidate.** `rust-0.3.0-rc1` was
  built locally from main at `74b3d2e82` with `VERSION=0.3.0`; no tag, no
  publish ([`candidate.json`](../../../../evidence/cutover/candidate.json)).
  - **Gates:** e2e-0, e2e-1, e2e-2, e2e-3a, e2e-3 and e2e-4 ran on the
    candidate under one run, `m13b-r1`; the dev VM was rebuilt from it and
    refuses unless the installed binary reports `0.3.0`. Go stays v0.2.4.
  - **What the run found:** two journeys still expected the installed Rust
    binary to print `0.2.4`. A harness pin, not a product defect; both
    reran green under `m13b-r1` (retired with their cause).
  - **Receipts on the candidate:** the contract suites (all green), seam
    stage `m13b` (133 compliant, 17 unported, no gap), the arm64 clean
    install, and the local distribution checks
    ([`distribution.json`](../../../../evidence/cutover/distribution.json)):
    the read-only canary on a locally packed 0.3.0 launcher, and the site
    preview from the candidate's catalog. The preview differs from Go's
    after the D19–D24 renames in exactly the four tools D28 changed.
  - **Harness:** the `reject-without-audit-writes` contract pinned the
    release number in `serverInfo.version`; it now accepts any release
    version. Readiness gains the `candidate` item: it fails unless every
    gate, the contract receipt and the arm64 receipt ran this one set and
    the sources are unchanged since.
  - **Result:** `make cutover-readiness` passes with only e2e-5, WSL2, Q4
    and Q18 not passed. Tasks 6.3 and 6.4 stay open.
- **m16 (2026-11-11): hardening.** The agent was attacked with hostile
  input, host faults and supply-chain drift; every attack is a repeatable
  check ([`evidence/hardening`](../../../../evidence/hardening/README.md)).
  - **Inventory and fuzzing:** 22 untrusted entry points, each covered by
    one of 17 cargo-fuzz targets (stable toolchain, `--sanitizer none`) or
    a proptest property (D13 redaction, schema validation, canonical
    resource identity, connector diagnostics). CI fuzzes each target for
    20 s; three local passes ran 60 s per target (a first was retired). Every crash is a
    committed regression input replayed by `cargo test`.
  - **Findings fixed:** F1 (Unicode whitespace in resource ids, D30), F2
    (a panic on a multi-byte `Authorization` header), A1 (`/mcp` body read
    before its limit, D29), F3 (a full state directory let an effectful
    call run with no audit row; now refused with `state_storage_full`,
    D31), F4 (`/health` stalled every connection behind a hung `incus`),
    F5 (signed `\u` and percent escapes accepted). Open observations: A2
    (relay body unbounded), A3 (bootstrap `Host` rule, as specified), O1
    (audit rows never pruned; retention is not specified).
  - **Gate e2e-6:** seven fault journeys on transient agents in the dev VM
    (D31): full state directory, truncated store, SIGKILL during a plan
    and during task writes, hung and garbage `incus`, clock stepped back,
    admission under pressure and the D29 body bound, and a 15-minute
    resource budget (`resource-budget.json`: RSS +15.9 MB, FDs and threads
    flat, store 3,455 bytes per call, 27,390 calls with no error). The
    budget's first absolute store limit had no measured basis and is now
    per call.
  - **Supply chain:** dependency upgrades for the cargo-deny advisories
    (rustls, rustls-webpki, tokio, ruzstd, rsa, sha1/sha2, aes-gcm,
    rusqlite); `deny.toml` with one accepted advisory (unsafe-libyaml, Q30);
    `make supply-chain` and `make reproducible-build` (two offline locked
    builds, byte-identical) in CI; a CycloneDX SBOM in the release set.
  - **Candidate:** `rust-0.3.0-rc4` (9c8ff2d4c). Runs `m16-r1` (rc2, F5
    found) and `m16-r2` (rc3, a `cargo fmt` change to the sources) were
    retired with their cause; all gates pass on `m16-r3`, with the contract
    suites, seam stage `m16`, the arm64 install and the distribution
    checks recaptured on rc4.
  - **Result:** `make cutover-readiness` passes with only e2e-5, WSL2, Q4
    and Q18 not passed. Tasks 6.3 and 6.4 stay open.
- **m18 (2026-11-14): the 0.3.0 candidate carries no known secret leak.**
  A4 and A5 were found on 0.4.0 code (m15, m17), so the 0.3.0 packet did
  not list them. Measured on `rust-0.3.0-rc4`'s product code first
  (`evidence/m18/before.log`): `env` run through the command runner held
  `MCP_AUTH_TOKEN`, the OAuth clients and the provider credentials (A4),
  and neither the serving relay (A2) nor a provider's `/mcp` (A5) answered
  before an oversized body ended.
  - **Decision D43:** D40 and D41 apply to 0.3.0 as declared divergences
    from Go v0.2.4, with no new setting. D42 adds two settings, so it stays
    0.4.0 only, and O1 stays open in 0.3.0.
  - **Fix:** `Env::for_child` at 0.3.0's seven spawn sites (the console,
    the eighth, is 0.4.0's); the relay's 32 MiB and a provider's 4 MiB
    bounds, 413 beyond. Three entry points and two properties join the
    hardening inventory; a clean 60 s fuzz pass ran before the build.
  - **Gate e2e-6:** `e2e6.child-env` reads a recipe step's `systemd-run`
    child from `/proc` (0.3.0 serves no console), `e2e6.pressure` sends a
    1 GiB declared body to the serving relay, and `e2e6.provider-body` sends
    one to the release's k3s provider executable: 9 journeys, 11
    requirements.
  - **Candidate:** `rust-0.3.0-rc5` (d4f8c8745); all gates pass on
    `m18-r1`, with the contract suites, seam stage `m18`, the arm64 install
    and the distribution checks recaptured on rc5.
- **m19 secret exposure sweep (D46-D51).** `e2e6.secret-sweep` plants a
  marker per secret class and searches argv (strace and bpftrace), every
  environment, the journal, the store, files and responses.
  - **Before:** on rc5 (`m19-before-030`) and rust-0.4.0-rc3
    (`m19-before-040`): the public-MCP tunnel token on cloudflared's argv
    (S1), the cluster agent's bridge token on argv, in sudo's journal entry
    and in a 0644 config (S4), the relay's upstream token in the store (S5).
    Unit tests found S2, S3 and S6 on paths the dev VM cannot reach.
  - **Fix:** D46 states the rules; D47 to D51 fix the findings
    (`openspec/changes/secret-placement`). Each fix has a test that failed
    first.
  - **Candidate:** `rust-0.3.0-rc6` (b304544ee); all gates pass on
    `m19-r1` (e2e-6: 10 journeys, 14 requirements), with the contract
    suites, seam stage `m19`, the arm64 install and the distribution checks
    recaptured on rc6. On `rust-0.4.0`: `rust-0.4.0-rc4` (2d2f51d20);
    all gates pass on `m19-r2` (e2e-6: 9 journeys, 21 requirements), with
    the same receipts recaptured on rc4.
- **m21 release path (D52).** `e2e4.upgrade-chain` (gate e2e-4 on
  `rust-0.4.0`) runs Go v0.2.4, then 0.3.0, then 0.4.0, then a rollback to
  0.3.0 on one host.
  - **Finding:** on rc6, 0.3.0's public-MCP connector tools always failed
    their origin probe with HTTP 401 (U1); D52 makes the probe mint its
    token in process, as D8 requires.
  - **Candidate:** `rust-0.3.0-rc7` (cf151caa7); all gates pass on
    `m21-r1`, with the same receipts recaptured on rc7.
- **m22 outcome audit.** The harness fails a journey with
  `unchecked-outcome` when a tool call or task poll has no assertion
  deciding its outcome, or returns an error no assertion expects
  (`evidence/m22`).
  - **Findings:** one journey defect (`e2e6.store-damage`'s task failed on
    the user bus, unasserted) and four expected refusals, each now asserted
    with its text; no product defect.
  - **Candidate:** `rust-0.3.0-rc7` unchanged; all gates pass under the rule
    on `m22-r1`.
- **m23 effect confirmation.** The harness fails a journey with
  `unconfirmed-effect` when a mutation step it expects to succeed is not
  named in `confirms` by a later guest, HTTP, fetch or read-tool step that
  checks the effect (`evidence/m23`). 217 unconfirmed steps on main, 279 on
  `rust-0.4.0`, now none.
  - **Findings:** two journey defects (`e2e2.data` checked SQLite removal
    at a path the agent never uses; m23's own draft read-back of
    `e2e1.restart`'s resubmission assumed the wrong status); no product
    defect.
  - **Candidate:** `rust-0.3.0-rc7` unchanged; all gates pass under both
    rules on `m23-r1`; `rust-0.4.0-rc4` unchanged, all gates pass on
    `m23-r2`.
- **m24 effect allowances.** The harness fails a journey with
  `unused-allowance` when an effects pattern matches no change (or, for
  `persist`, no residue) of its own run, and with `broad-allowance` when a
  pattern covers a whole tree; a host-dependent pattern is `optional` with
  its reason (`evidence/m24`). Main had 122 unused allow, 14 unused persist
  and 46 broad patterns; `rust-0.4.0` 138, 17 and 61; now none.
  - **Findings:** journey defects only: an allowed traversal-escape target,
    patterns for kinds the state never records, stale units, whole-tree
    patterns, persist without residue; no product defect.
  - **Candidate:** `rust-0.3.0-rc7` unchanged; all gates pass under the
    three rules on `m24-r1`; `rust-0.4.0-rc4` unchanged, all gates pass
    on `m24-r2`.
- **e2e-5.** Blocked in `evidence/e2e/gates.json`: it waits on the owner
  (the Platform repository).

## 4. The catalog and provider matrix

Catalog parity is checked per cell and never across cells, because different
provider sets legitimately expose different catalogs:

| Mode \ providers | none | incus | incus + k3s | incus + cloudflare | incus + tailscale | incus + ollama | incus + hostos | all |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| standalone (gate off) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| standalone (gate on) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| platform | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| × prefixed names | sampled: one column per mode | | | | | | | |

M0 confirms which cells Go actually supports. An unsupported cell is recorded
as such, with the Go evidence, rather than silently dropped.

## 5. What a milestone's evidence bundle contains

```text
evidence/<milestone>/<run-id>/
  provenance.json      go sha/tree, rust commit, binary + fixture hashes
  matrix.json          mode × provider cells exercised
  scenarios/<id>/
    go/   rust/        raw observations (http, stdout, trace.jsonl, db dump)
    diff.json          canonical diff after typed masks (empty = pass)
  canaries.json        mutation-canary results (must all be red)
  summary.json         pass / fail / unverified per manifest item
```

The verifier reads only `summary.json` plus `provenance.json`, and it
re-checks their hashes against the raw files. A hand-edited summary fails.

## 6. Decisions needed from owners before or during implementation

| # | Decision | Recommendation | Why |
| --- | --- | --- | --- |
| D1 | Keep the SQLite schema and layout bit-compatible for cutover (M5) | **Yes** | This turns conversion into a verified identity, makes rollback symmetric, and removes the largest cutover risk. Any reorganization can be a separate change later. |
| D2 | Port provider executables to Rust (M9) | **Defer, per provider; superseded by D26 (2026-11-02)** | They sit behind a versioned process contract. Porting them is not needed to prove core parity, and it adds five more parity surfaces. |
| D3 | `host-agent-windows-x64.gz` is built by Go `make artifacts`, but the spec limits native execution to Linux and WSL2, and the npm launcher rejects Windows | **Record as a parity item and ask the owner** | Dropping the artifact silently would be a removed capability. Shipping it would need its own contract. |
| D4 | T2 sandbox infrastructure (where the nested-Incus VMs run) | A dedicated, disposable pool with no shared Incus, Kubernetes, or tunnel state | `AGENTS.md` forbids mutating shared runtime to validate. |
| D5 | Staging Platform identity for M11 | A dedicated `parity-rs-*` ID and tenant | Spec: distinct identity, never inferred. |
| D6 | Go rebase cadence while Rust is built | Rebase at each milestone exit, not continuously | This bounds churn and keeps evidence attributable. |
| D7 | Observable legacy surface ([legacy-inventory.md](legacy-inventory.md) class O) | Retire it in Go first through a separate OpenSpec change, then rebase | Rust never builds shims that will be deleted anyway. The parity principle holds because Rust still matches Go exactly, just a newer Go. |
| D8 | OAuth token issuance | **Decided (owner, 2026-10-01): Rust diverges.** Rust implements the stricter [`oauth-issuance`](../2026-11-28-secure-oauth-issuance/specs/oauth-issuance/spec.md) contract; Go is not changed. Every affected Go-vs-Rust comparison declares the divergence by citing D8, and a Rust contract suite verifies the behaviour | Issuance must be backed by a credential or operator approval. The owner approved deviating from Go where the deviation is an improvement. |
| D9 | go-sdk `MCPGODEBUG` compatibility flags (finding F-7) | **Do not reproduce; ask the owner** | The Go agent inherits SDK switches (`disablelocalhostprotection`, `allowsessionsinstateless`, `disablecontenttypecheck`, ...) from any process environment. They are undocumented, not part of the Host Agent contract, and one of them disables the DNS-rebinding guard. Rust implements the default behaviour, which is identical to Go with the variable unset. |
| D10 | Standalone mutation gate | **Decided (owner, 2026-10-02): Rust diverges.** With standalone mutations disabled, Rust runs only tools whose catalog effect is `read` ([`standalone-read-only-gate`](../2026-11-28-standalone-read-only-gate/specs/standalone-read-only-gate/spec.md)); Go is not changed. The catalog stays under Go parity, and a Rust contract suite with canaries verifies the gate | The gate derives from the same effect classification clients see, and fails closed when an effect is not known to be `read`. |
| D11 | Audit writes for rejected calls | **Decided (owner, 2026-10-02): Rust diverges.** The enumerated invalid MCP requests and closed standalone gate leave no audit writes ([`reject-without-audit-writes`](../2026-11-28-reject-without-audit-writes/specs/reject-without-audit-writes/spec.md)); Go is not changed. The invocation count is the only declared state difference, and the Rust contract fingerprints every database row before and after rejection and restart | Rejected work must produce neither execution effects nor durable audit writes. Startup provisioning, accepted calls and D8 OAuth auditing keep their existing contracts. |
| D12 | Operation record for task-aware calls refused at binding or admission | **Decided (owner, 2026-10-02): Rust diverges.** Go's `createAsyncTask` persists an `operations` row before resolving the binding and admitting the call (`server.go:1642-1652`); Rust refuses first and records nothing durable ([`refuse-before-operation-record`](../2026-11-28-refuse-before-operation-record/specs/refuse-before-operation-record/spec.md)). The task wire (`working`, then `completed` with the same typed error) is unchanged. The `operations` row count is the only declared difference, and a Rust contract suite with canaries verifies it | A refused call must not leave a durable operation that never ran; this extends X2 to the task path. |
| D13 | Unmarked-field projection (M5) | **Decided (owner, 2026-10-04): approve the stricter durable-projection contract, implemented as two named policies.** The owner chose the long-term-correct behavior over carrying Go's gap forward, then a second finding sharpened the implementation: Go's pinned `redactTaskResult` already runs a task-aware tool's *delivered* result through the same schema projection as its durable copy, so a single stricter function would also have hidden open-schema content from a caller's own `tasks/get` result -- a real functionality loss with no security benefit, since that caller already owns the data. `crates/host-agent/src/evidence.rs` now exposes `redact_for_delivery` (Go's original behavior, unchanged: only `writeOnly` is ever hidden from a caller) and `redact_for_storage` (D13's stricter, fail-closed default: an unmarked/open-schema value -- no `properties` entry, no typed `additionalProperties`, including a bare `additionalProperties: true` -- is redacted before it reaches a durable sink). `redact_task_result` (what `tasks/get` returns, live and after restart) uses delivery; `redact_task_args` and the `capability_invocations` audit row use storage. The Go agent is unchanged. Declared and specified in [`redact-unmarked-projections`](../2026-11-28-redact-unmarked-projections/proposal.md) (new `evidence-redaction` capability), verified by its own contract suite with Rust canaries, same shape as D8. See [the owner decision record](../../../evidence/m5/unknown-projection/owner-decision.md) for the two options weighed. | Matching Go and Rust alone did not satisfy the current never-persist-unmarked-field text, and the owner judged Go's gap not worth preserving. A single blanket policy would have silently traded a storage-only hardening for a caller-visible regression; splitting by destination (delivered vs. durable) gets the security improvement without that cost. Changing durable retention (not what a capability accepts or returns) is exactly the kind of improvement D8 already set precedent for declaring rather than silently porting. |
| D14 | Three-role capability seam for every capability | **Decided (owner, 2026-10-11).** Every Rust capability, built-in or external, has a Service Definition, a Service Provider registered in the service context, and a Consumer ([`three-role-capability-seam`](../2026-11-28-three-role-capability-seam/specs/capability-seam/spec.md)). It applies to every capability implemented or changed from now on (M8, M9 and later). M1–M7 capabilities are listed as seam gaps and revised under their own parity gates; the revision must leave no gap before M8 starts. Built-in and external capabilities follow one architecture and differ only in distribution, trust and declared Go-observable contracts; built-in identities use the reserved `host-agent:` prefix, so no provider can reach a built-in family. The published catalog, revision and errors stay identical to Go; the Go agent is not changed | Go applies ADR 0002's three-role rule only to external providers, which left two paths and a duplicated host-platform capability (built-in `detect_host_platform` and the uninstallable `hostos` provider). One registration path makes every capability's contract, implementation and consumers explicit and verifiable. |
| D15 | ollama provider in the Rust migration | **Decided (owner, 2026-10-12): out of scope.** The ollama provider is not a Rust migration target: it leaves the M7 exit gate and the inventory (its recipes and catalog cell). Rust behaviour does not change; its existing ollama journey still matches Go. hostos stays in scope: Go's install refuses it (no recipe), and Rust's identical refusal is its parity | The owner removed ollama from the migration; pinned Go cannot complete its journey (its teardown plan fails Go's own validation). |
| D16 | Provider family publication on a failed candidate | **Decided (owner, 2026-10-12): Rust diverges.** Rust validates a candidate before displacing other providers' family operations, so a failed candidate leaves the prior registry, catalog, executable bindings and MCP tools intact ([`atomic-provider-family-publication`](../2026-11-28-atomic-provider-family-publication/proposal.md)); Go is not changed | Go loses the displaced tools on the next publication after a failed candidate, while the displaced provider stays active. |
| D17 | A null provider input-request entry | **Decided (owner, 2026-10-12): Rust diverges.** Rust refuses a null input-request entry with the decode error `nil InputRequest entry` and keeps serving ([`reject-null-provider-input-requests`](../2026-11-28-reject-null-provider-input-requests/proposal.md)); Go's SDK panics and the process exits | A provider must not be able to crash the agent; a crash has no client contract worth preserving. |
| D18 | Durable record of a delegated callback child that never starts | **Decided (owner, 2026-10-12): extend D12 (option A).** A delegated child that is never acknowledged, refused or expired leaves no durable row; after a restart its handle is unknown ([`unadmitted-callback-task-record`](../2026-11-28-unadmitted-callback-task-record/proposal.md)). The owner asked for the long-term behaviour; durable operation records hold only admitted work | One rule for every task-aware call: persist only what was admitted. Go's row for a never-started child stays `working` forever. |
| D19 | Provider-neutral host tool names | **Decided (owner, 2026-10-12): neutral names, with Go aliases.** Rust publishes `install_virtualization_stack`, `uninstall_virtualization_stack`, `probe_virtualization_gpu`, `terminate_host_vm_distribution`, `shutdown_host_vm_subsystem`, `compact_host_vm_disk`, `ensure_container_engine` and `ensure_local_cluster_runtime`, and the field `packageName` for `incusPackage`. Each Go name stays a hidden, deprecated `tools/call` alias that reaches the same Consumer, until cutover ([`neutral-host-tool-names`](../2026-11-28-neutral-host-tool-names/proposal.md)). Catalog revisions change; each Rust revision is pinned with its Go pair, and the difference is declared as `D19.neutral-host-tool-names` | Under D14 only a Service Provider names its implementation; the aliases keep Platform and recipes working until cutover. |
| D20 | Error text for a corrupt zstd block | **Decided (owner, 2026-10-12): declare it, do not port the decoder.** For a corrupt compressed block, `extract_host_archive` fails as Go does, with the same `extract host archive: ` prefix and the same tree, but the text after it is the Rust decoder's own ([`zstd-corrupt-block-error-text`](../2026-11-28-zstd-corrupt-block-error-text/proposal.md)). Frame-level and tar faults keep Go's exact text. Declared as `D20.corrupt-zstd-block`, only in `host-domain.archives.corrupt-blocks` | Matching klauspost's internal messages would mean porting its decoder. Recipe archives are sha256-verified before extraction. |
| D21 | Provider-neutral instance tool names | **Decided (owner, 2026-10-14): extend D19.** Rust publishes `reset_virtualization_stack` for `reset_incus_stack` and the field `hostGpuLibs` for `provision_container.wslGpuLibs`; the Go names stay hidden, accepted aliases until cutover ([`neutral-instance-tool-names`](../2026-11-28-neutral-instance-tool-names/proposal.md)). The owner also confirmed D19's use on durable rows (M5 shape) and on the secret sweep's catalog | Under D14 only a Service Provider names its implementation; one name map keeps the catalog and the parity divergence in step. |
| D22 | Provider-neutral cluster tool names | **Decided (owner, 2026-10-16): extend D19.** Rust publishes `get_cluster_resource`, `delete_cluster_resource`, `get_cluster_resource_status`, `list_cluster_events`, `put_cluster_secret`, `exec_cluster_command`, `list_compute_clusters`, `install_cluster_package` and `render_cluster_package` for Go's `get_k8s_resource`, `delete_k8s_resource`, `get_k8s_resource_status`, `list_k8s_events`, `put_k8s_secret`, `exec_kubernetes_command`, `list_kubernetes_clusters`, `install_helm_chart` and `render_helm_template`; the Go names stay hidden, accepted aliases until cutover ([`neutral-cluster-tool-names`](../2026-11-28-neutral-cluster-tool-names/proposal.md)). No field is renamed | Under D14 only a Service Provider names its implementation; one name map keeps the catalog and the parity divergence in step. |
| D23 | Provider-neutral OCI selector values | **Decided (owner, 2026-10-17): extend D19 with values.** Rust publishes `container-engine`, `image-builder` and `build-daemon` for Go's `podman`, `buildah` and `buildkit` in the `builder` field (`ensure_oci_builder`, `build_and_push_oci_image`) and the `runtime` field (`configure_oci_storage`, `inspect_container_storage`, `cleanup_container_storage`), in inputs and results. Go's values stay hidden, accepted aliases until cutover; host state keeps Go's values ([`neutral-oci-selector-values`](../2026-11-28-neutral-oci-selector-values/proposal.md)). The owner chose this over keeping Go's values | Under D14 only a Service Provider names its implementation; the nine OCI tool names are already neutral. |
| D24 | Write-only PostgreSQL relay token | **Decided (owner, 2026-10-19): mark it.** Rust publishes `relayToken` `writeOnly` in `release_postgresql_service_relay` and under `localRelay` in `get_postgresql_service_status`, `reconcile_postgresql_service` and `remove_postgresql_service`, so the schema-driven storage projection redacts it in every durable row. Go leaves it unmarked and stores it verbatim in `capability_invocations` ([`write-only-relay-token`](../2026-11-28-write-only-relay-token/proposal.md)). The owner chose this over keeping Go's behaviour | A relay token is a credential; the M8e goal requires that no credential reach a row unredacted. |
| D25 | One writer per instance state | **Decided (owner, 2026-11-01): option A, lock in Go and Rust.** Each agent takes an exclusive, non-blocking lock on its instance state before opening any store or binding its listener; a second agent on the same instance refuses identically on both implementations, including across Go and Rust. The details were confirmed on 2026-11-01 as design.md proposes them. The Go change is merged in wunderous/host-agents#28 (`29103271`) and released in v0.2.4 (`c9f9e775`). **Done:** parity is rebased onto v0.2.4 and Rust takes the same lock; the writer-lock drill (Go/Go, Rust/Rust, Go then Rust, Rust then Go, then a SIGKILL) and the clean-machine user/bootstrap refusal pass, and gates m0–m6, m8a–m8f, m10, m12a, m12b and d25 pass on evidence/d25 ([`state-directory-writer-lock`](../2026-11-28-state-directory-writer-lock/design.md)) | M12 validation 4 and task 4.4 ask for the lock, and only a lock on both sides protects Go -> Rust -> Go rollback. |
| D26 | Provider executables in the Rust release | **Decided (owner, 2026-11-02): port.** hostos, cloudflare, tailscale and k3s become Rust executables matching the pinned Go ones (M9); ollama stays out (D15). Until a provider's m9 gate passes, the release ships the Go executable from the pinned v0.2.4 GitHub release, never a build from the Go tree ([`port-provider-executables`](../2026-11-28-port-provider-executables/proposal.md)). |
| D27 | Authority after the parity record | **Decided (owner, 2026-11-04): the spec.** Rust is developed against the contract spec, the accepted decisions and the frozen v0.2.4 record, not against Go. CI drops the Go/Rust comparison and runs the Rust-only suites; the committed parity evidence is historical; M13 becomes spec-based. Behaviours only Go decided are owner questions ([`rust-spec-authority`](../2026-11-07-rust-spec-authority/questions.md)) | The parity record is complete; comparing with Go would block every improvement on it. |
| D28 | Answers to the open spec questions and cutover items | **Decided (owner, 2026-11-07).** Cutover evidence is the e2e gates, the contract suites, conversion and rollback evidence, and e2e-5 once Platform staging exists; a 14-day rollback window with Go kept selectable; the first Rust package is 0.3.0 with the Rust catalog, npm postponed; Rust refuses a state directory another agent holds; Q0-Q28 answered ([`owner-decisions-2026-11-07`](../2026-11-07-owner-decisions-2026-11-07/proposal.md)) | Turns the parity record's open questions into spec, fixes or recorded blockers. |
| D29 | An authenticated `/mcp` body was read whole before the 4 MiB limit (m16 finding A1) | **Decided (owner, 2026-11-10): bound the read.** At most 4 MiB is read; a larger body gets the SDK's existing 413 before the envelope is parsed ([`bound-mcp-request-body`](../2026-11-28-bound-mcp-request-body/proposal.md)) | One request could make the agent hold a body of any size. The only observable change: an oversized malformed body gets 413, not 400. |
| D30 | A resource id with Unicode whitespace other than space, tab, CR and LF changed identity when its printed URI was parsed (m16 finding F1) | **Decided (owner, 2026-11-10): refuse such ids**, in `Uri::new` and `Uri::parse` ([`resource-id-unicode-whitespace`](../2026-11-28-resource-id-unicode-whitespace/proposal.md)) | The spec forbids rewriting IDs; refusing keeps every accepted URI round-trip stable. |
| D31 | Outcomes of host faults the spec did not state: a full state directory, a damaged store, a hanging or garbage-printing command, a clock stepped back | **Decided (owner, 2026-11-10): the outcomes in [`host-fault-outcomes`](../2026-11-28-host-fault-outcomes/proposal.md)**, checked by gate e2e-6 | Journeys must not guess an outcome; these were proposed with the m16 goal's rule (a typed refusal or a clean resume, no half-written state). |
| D32 | `list_secret_keys` is published, but neither Go v0.2.4 nor Rust implements it (Q18) | **Decided (owner, 2026-11-11): implement** key names only, never values ([`implement-list-secret-keys`](../2026-11-28-implement-list-secret-keys/proposal.md)) | Answers Q18; e2e3a.workload drops its `exec_cluster_command` workaround |
| D33 | `list_configmap_keys` is published but not implemented | **Decided (owner, 2026-11-11): implement** key names only ([`list-configmap-keys`](../2026-11-28-list-configmap-keys/proposal.md)) | A capability Go never had (goal m15) |
| D34 | `inspect_workload` is published but not implemented, and its output fields are not declared | **Decided (owner, 2026-11-11): implement** a fixed Deployment projection with environment names and references, never values ([`inspect-workload`](../2026-11-28-inspect-workload/proposal.md)) | A capability Go never had (goal m15) |
| D35 | `configure_network` is published but not implemented | **Decided (owner, 2026-11-11): implement** one bridged NIC with the published defaults ([`vm-bridged-nic`](../2026-11-28-vm-bridged-nic/proposal.md)) | A capability Go never had (goal m15) |
| D36 | `remove_vm_network_device` is published but not implemented | **Decided (owner, 2026-11-11): implement** removal of one NIC from the instance's own configuration ([`remove-vm-network-device`](../2026-11-28-remove-vm-network-device/proposal.md)) | The undo of D35 (goal m15) |
| D37 | `register_kubernetes_cluster`, `list_agents`, `install_provider_tools` and `uninstall_provider_tools` are published but not implemented, and describe work the Host Agent does not own | **Decided (owner, 2026-11-11): withdraw** them from the catalog ([`withdraw-platform-and-legacy-provider-tools`](../2026-11-28-withdraw-platform-and-legacy-provider-tools/proposal.md)) | Platform owns registration and the bridge; `opute.provider.*` owns the provider lifecycle. A contract change: the catalog revision changes |
| D38 | A console session: the catalog promises the serial console, Go v0.2.4 ran `incus exec <vm> -- bash -il` | **Decided (owner, 2026-11-11): the serial console**, `incus console <instance>` ([`vm-console-session`](../2026-11-28-vm-console-session/proposal.md)) | What the description promises, and no implicit root shell; a departure from Go |
| D39 | Console output over MCP: Go's MCP path discarded it | **Decided (owner, 2026-11-11): pull from a 64 KiB buffer**, returned by `send_console_input` in new `output` and `closed` fields ([`vm-console-session`](../2026-11-28-vm-console-session/proposal.md)) | Plain request and response works on every client; an output-schema change |
| D40 | A child process inherited the agent's whole environment, its bearer and provider credentials included (m15 finding A4) | **Decided (Host Agent owner, delegated 2026-11-11): an allowlist** for every child, never a secret-named variable ([`child-process-environment`](../2026-11-28-child-process-environment/proposal.md)) | The tools the agent runs no longer see its settings; Go passed the whole environment |
| D41 | The serving relay and the provider executables' `/mcp` read a request body whole (m16 finding A2, m17 finding A5) | **Decided (Host Agent owner, delegated 2026-11-11): bound both reads**, 32 MiB for the relay, the SDK's 4 MiB for providers, 413 beyond ([`bound-relay-request-body`](../2026-11-28-bound-relay-request-body/proposal.md)) | An oversized body is refused before it is held |
| D42 | Audit rows were never pruned (m16 observation O1) | **Decided (Host Agent owner, delegated 2026-11-11): keep 30 days and 50,000 rows** by default, pruned in the background, never a row whose operation is working; finished operations follow after their task's one-hour TTL ([`audit-retention`](../2026-11-28-audit-retention/proposal.md)) | Two new settings with stated defaults; the store stops growing at the bound |
| D43 | D40 to D42 were decided on 0.4.0 code; the 0.3.0 candidate `rust-0.3.0-rc4` has A4, A2 and A5 too (measured in goal m18, `evidence/m18`) | **Decided (Host Agent owner, delegated 2026-11-11), goal m18: D40 and D41 apply to 0.3.0** from `rust-0.3.0-rc5`, as declared divergences from Go v0.2.4. **D42 stays 0.4.0 only**: it adds two settings, a contract change the parity release does not take, so O1 stays an open observation in 0.3.0 | rc5 replaces rc4 as the 0.3.0 candidate; no new setting, tool or endpoint |
| D44 | A plan or recipe node that starts a plan run of its own waits forever for the heavy admission slot its enclosing run holds; the validators named only `run_host_plan` and `run_runtime_recipe` (found in goal m20, `evidence/m20`) | **Decided (Host Agent owner, delegated 2026-11-11), goal m20: refuse all seven tools that start a plan run** as an action, compensation, recovery or recipe validation, before any side effect; a provider is installed by a typed call before the recipe that uses it ([`refuse-nested-plan-runs`](../2026-11-28-refuse-nested-plan-runs/proposal.md)) | A plan that cannot finish is refused at validation; 0.4.0 only, from rc3; no new tool, setting or default |
| D45 | A plan node with a validation and no action failed at once when a dependency was applied in the same run: the executor skipped its preflight to force an action it does not have; Go v0.2.4 does the same (found in goal m20, `evidence/m20`) | **Decided (Host Agent owner, delegated 2026-11-11), goal m20: a node without an action always evaluates its validation**, polling within its timeout; an applied dependency still forces an action ([`validation-only-node-validates`](../2026-11-28-validation-only-node-validates/proposal.md)) | A plan can wait for an effect an earlier node started; 0.4.0 only, from rc3; no new tool, setting or default |
| D46 | No check covered where a secret goes besides a child's environment (D40): argv, file modes, the journal, the store, responses (goal m19) | **Decided (Host Agent owner, delegated 2026-11-11): three placement rules** (never on a command line; a file holding one is 0600 and the agent's user's; logs, the store and responses only redacted), checked on every candidate by `e2e6.secret-sweep` ([`secret-placement`](../2026-11-28-secret-placement/proposal.md)) | Findings S1 to S6 on rc5 and rc3, fixed by D47 to D51 |
| D47 | The public-MCP connector put its tunnel token on cloudflared's argv (S1) | **Decided (Host Agent owner, delegated 2026-11-11): `TUNNEL_TOKEN`** from the unit's 0600 token file ([`public-tunnel-token-environment`](../2026-11-28-public-tunnel-token-environment/proposal.md)) | The token file's format and the tool's result do not change |
| D48 | The Cloudflare provider's host-placed and HA connectors put the run token in `ExecStart`, the HA unit at 0644 (S2, S6) | **Decided (Host Agent owner, delegated 2026-11-11): `--token-file`** with a 0600 file, as the container and Kubernetes placements already do ([`cloudflare-connector-token-file`](../2026-11-28-cloudflare-connector-token-file/proposal.md)) | One new 0600 file per host or HA connector, removed with it |
| D49 | The Tailscale join ran `tailscale up --authkey="$auth_key"` (S3) | **Decided (Host Agent owner, delegated 2026-11-11): `--auth-key=file:/dev/stdin`** ([`tailscale-auth-key-file`](../2026-11-28-tailscale-auth-key-file/proposal.md)) | None outside the guest |
| D50 | `install_cluster_agent` carried the bridge token base64-encoded in the argv of `bash`, `sudo` and `incus exec`, logged by sudo, and wrote the config 0644 (S4) | **Decided (Host Agent owner, delegated 2026-11-11): the config on stdin, written 0600** ([`cluster-agent-config-stdin`](../2026-11-28-cluster-agent-config-stdin/proposal.md)) | The install script is Go's without the embedded config |
| D51 | `ensure_local_llm_relay.upstreamToken` was stored verbatim (S5) | **Decided (Host Agent owner, delegated 2026-11-11): publish it `writeOnly`** through D24's list ([`write-only-relay-upstream-token`](../2026-11-28-write-only-relay-upstream-token/proposal.md)) | The catalog revision changes |
| D52 | 0.3.0's public-MCP connector probes asked the agent's own token endpoint for a secretless `opute-mcp-host` token, which D8 refuses, so `ensure_public_mcp_tunnel` and `ensure_public_mcp_quick_tunnel` always ended in HTTP 401 (U1, found by `e2e4.upgrade-chain` in goal m21) | **Decided (Host Agent owner, delegated 2026-11-11): an in-process probe token, as D8 requires** ([`self-probe-in-process-token`](../2026-11-28-self-probe-in-process-token/proposal.md)): minted in `authz.sqlite`, bound to the probed resource for 300 s, revoked after | 0.3.0 only; 0.4.0 keeps platform-neutral's N4 probe |
| D53 | Every provider executable listened on every interface with no authentication, as Go's did; a guest on a host bridge could call the K3s provider's tools, which run `incus` as the provider's user (P1, found by m25's widened observer) | **Decided (Host Agent owner, 2026-11-21): listen on `127.0.0.1` only** ([`provider-loopback-listen`](../2026-11-28-provider-loopback-listen/proposal.md)) | No new setting; a provider reached from another host needs a local proxy; 0.3.0 and 0.4.0 |
| D54 | D28 kept Go installed and selectable for 14 days after a host's cutover; the owner judged that far too long for development machines | **Decided (owner, 2026-11-23): 5 minutes** ([`rollback-window-five-minutes`](../2026-11-23-rollback-window-five-minutes/proposal.md)) | The spec, packet section 5 and the readiness item name 5 minutes; nothing in code enforces the window | Retiring Go on a host (task 6.4) may follow 5 minutes after its cutover, still as a separate decision |
| D55 | One switch (`OPUTE_HOST_ALLOW_MUTATIONS`) gave every caller the same mutation authority, the unit and launcher still carried `OPUTE_AGENT_MODE` and `OPUTE_STANDALONE_ALLOW_MUTATIONS` for rollback, and `tools/list` published no annotations | **Decided (owner, 2026-11-24): per-client authority, no compatibility; 0.5.0** ([`per-client-mutation-authority`](../2026-11-28-per-client-mutation-authority/proposal.md)); published as 0.5.0 on 2026-11-24 | OAuth scopes `read`/`mutate`; the bootstrap bearer mutates only with `--allow-mutations`; refusals name the grant; `readOnlyHint`/`destructiveHint` from the effect; the old settings go everywhere | Rollback to 0.4.0 or 0.3.0 comes up read-only (accepted). Measured: 0.4.0 exits on the 0.5.0 unit's flag, so a rollback restores 0.4.0's unit (packet 9.4) |
| D56 | Under the default fail-closed enforcement, mutations through the npm launcher were refused (`host_resource_enforcement_unknown`) until the user wrote `opute-workload.slice` by hand; found by a fresh-user quickstart run (wunderous/opute-host-agent#76) | **Decided (owner, 2026-11-24): the launcher creates the slice on `--allow-mutations`; 0.5.1, launcher only** ([`launcher-workload-slice`](../2026-11-28-launcher-workload-slice/proposal.md)); published as 0.5.1 on 2026-11-24 | An existing slice is kept; no systemd user session refuses the start; a read-only start touches nothing; the agent and its fail-closed default are unchanged | A rollback to the 0.5.0 launcher leaves the file in place, and 0.5.0 works with it |
| D57 | m38 proved every Cloudflare connector live, but each placement had its own token delivery, teardown and rollback: the endpoint connector read `TUNNEL_TOKEN` from an env file (K1), the Kubernetes Secret was 0444 (K2), the HA endpoint's reference lived in memory and nothing removed it or the endpoint path's files (K4, K5), and system scope failed after minting (K6) | **Decided (owner, 2026-11-28): one connector** ([`one-cloudflare-connector`](../2026-11-28-one-cloudflare-connector/proposal.md)) | Every connector reads `--token-file` readable only by root and its identity; Kubernetes runs as 65532 with 0440; a durable record before minting drives one teardown and the rollback; `public-ingress.remove` and `remove_public_mcp_tunnel` are published; system-scope host connectors are refused before minting | Supersedes D47. Two details of the first proposal were changed after measurement (0400, system scope), as the proposal records |
| D58 | m37 found that `oauth approve`, `deny`, `revoke-consent`, `revoke-client` and `rotate-secret` logged their audit line only to the operator's stderr, so on a service install no operator decision reached the agent's journal (G3, Q-M37-1) | **Decided (owner, 2026-11-29): the agent logs them** ([`operator-audit-in-journal`](../2026-11-29-operator-audit-in-journal/proposal.md)) | The command also records its line in a new `operator_audit` table of `authz.sqlite`, in the decision's transaction; the agent logs each row with `source=operator` at start and before each request, then deletes it | Only adds a table; 0.5.7 rolls back over it and ignores the table |
| D59 | `oauth-approval-tool-and-provider-credential` (an MCP approval tool and a provider OAuth credential) had no journey or user: approval works through the CLI and co-located providers call back over loopback (Q-M37-2) | **Decided (owner, 2026-11-29): withdrawn** ([`oauth-approval-tool-and-provider-credential`](../2026-11-29-oauth-approval-tool-and-provider-credential/proposal.md)) | Archived with no spec delta; no tool, environment variable or credential changes | A later need gets a new change and decision |
| D60 | Every host runs a Rust release (0.3.0 to 0.5.8 published), yet `wunderous/host-agents` still carried the Go agent, its Go CI and the two open platform tasks: WSL2 (4.1, 5.1; no Windows runner) and Platform E2E (5.3, `e2e-5`; no Platform staging) | **Decided (owner, 2026-11-29): Go is retired; WSL2 and Platform E2E are out of scope.** WSL2 is an accepted gap. Task 5.3 moves to [`platform-e2e-validation`](../../platform-e2e-validation/proposal.md) (goal m42) | Go source, tests and the Go toolchain are removed from host-agents ([host-agents#55](https://github.com/wunderous/host-agents/pull/55)). Published v0.2.x releases stay, and v0.2.4 is the migration source: `m42.cutover` reran the cutover and rollback on 0.5.8. D3 is closed with no Windows artifact: none has shipped since 0.3.0, each release note says so, and the launcher rejects native Windows. That last part was m42's call, not the owner's | A Go host upgrades by starting Rust on its state and can roll back to v0.2.4 within D54's 5 minutes; this change is archived |
| D61 | A passive check of www.opute.io (2026-11-30) found no security headers and a version-naming Server header; every app published through `configure_service_domain` has the same gap unless it sets the headers itself | **Decided (owner, 2026-11-30): build the reviewed design** ([`ingress-security-headers`](../2026-11-30-ingress-security-headers/proposal.md)). Its three calls were decided as recommended: opt-in, HSTS always in `baseline`, a non-Traefik class refused | `configure_service_domain` gains `securityHeaders` (`none` or `baseline`) and `contentSecurityPolicy`; `baseline` publishes the Ingress with a Traefik middleware the agent labels as its own, and `none` and `remove_service_domain` delete only that middleware | 0.5.8 ignores the inputs; a middleware already published stays until the domain is republished or removed |
| D62 | Five Cloudflare-named tunneling tools and two K3s-named local-LLM tools are published beside neutral operations, against D14; and opute.io has no CAA records and DNSSEC off, with no typed way to set either | **Decided (owner, 2026-12-01): build the reviewed plan** ([`neutral-provider-capabilities`](../2026-11-30-neutral-provider-capabilities/proposal.md)). Q1–Q9 were decided as recommended: aliases declared in the provider manifest (`aliasOf`); the two host-exposure names become aliases too; the K3s tools are renamed; aliases stay until their own change; five DNS security operations under dotted IDs; no operation turns DNSSEC off; the live check signs opute.io and sets CAA only at `e2e-c*` names; the `cloudflared` resource type is left for its own change. **Amended (owner, 2026-12-01):** "Assume opute has no user so far besides us so breaking changes that are for the better are fine": no aliases are built; the former names are removed, and the default Cloudflare activation (1.1.0) publishes DNS security | The tunneling operations are published only under `opute.capability.tunneling.*`, and the seven former names and two dead dispatch names are unknown tools; `ensure_local_llm_cluster_proxy` and `remove_local_llm_cluster_proxy` are published with the K3s names as D19 aliases; the Cloudflare provider serves `opute.capability.dns-security.v1` | A caller of a former Cloudflare name, or of the 1.0.0 activation copy, is refused; 0.5.9 has no DNS security operations |
| D63 | D19, D21, D22 and D23 still accept 20 former tool names, 2 fields and 3 values as hidden aliases; `reconcile_serving_assignment` publishes `podman` where the OCI tools publish `container-engine`; `cloudflared` is a resource type beside `tunnel` | **Decided (owner, 2026-12-03): "Write and start and complete that goal"** (m47, [`one-name-per-effect`](../2026-12-02-one-name-per-effect/proposal.md)), Q1–Q4 as recommended: remove every alias; remove the `cloudflared` type; rename the serving `runtime` value and error text naming former tools, keep vendor terms that name the software a call installs or selects; keep the Go v0.2.4 migration source | Each former name is an unknown tool, in calls, plans and provider callbacks; each former field and value is refused; `cloudflared` is an unknown resource type; no stored state is rewritten | A caller of a former name, field or value is refused; 0.6.0 accepts them |
| D64 | An agent reconnects its durable active provider generations once, as it starts; a provider not answering then stays unpublished until the agent restarts again (found in m47-r2) | **Decided (owner, 2026-12-03): "the provider reconnect fix as m48"** ([`restore-late-providers`](../2026-12-03-restore-late-providers/proposal.md)), Q1–Q4 as recommended: retry a restore whose provider is not answering, waits doubling from 1 s to 30 s, until it is restored, stops being active or the agent stops; log and skip every other failure; report it in the log only; activation and a late restore take one lock | A provider that starts after the agent is restored without another restart; no tool, field, schema or record changes | 0.7.0 publishes a late provider's tools only after the agent restarts again |
| D65 | A recipe rerun after a partial run fails at the first creating node whose preflight reads a resource that does not exist yet ("resource not found"; found deploying axiom.opute.io in m49) | **Decided (owner, 2026-12-04): "In case you identify any gaps in the host agent or the recipe executor, etc. During the deployment address those and commit and merge and publish once done"** ([`rerun-after-partial-run`](../2026-12-04-rerun-after-partial-run/proposal.md)), Q1–Q3 as recommended: only admission's refusal of a URI no active resource has; only the preflight of a node with an action; recognized by its structured refusal, no wire change | A recipe that stopped part way finishes when run again; no tool, field, error code or record changes | 0.7.1 fails such a rerun at the preflight until what the first run made is removed by hand |
| D66 | There is no way to ask the npm launcher which version it runs: `--version` is taken as `start --version`, and `status` names no version, so bug reports guess both versions ([#81](https://github.com/wunderous/opute-host-agent/issues/81)) | **Decided (owner, 2026-12-05): "Yes, implement, merge, publish"** ([`launcher-version`](../2026-12-05-launcher-version/proposal.md)), Q1–Q3 as recommended: two plain lines; the binary's own `--version`; the binary resolved as `start` does; 0.7.3, launcher only | `version` and `--version` print both versions with no agent identity and start nothing; `status` adds `launcherVersion` and `agentVersion` | 0.7.2's launcher ignores the recorded `agentVersion`, so a rollback needs no cleanup |
| D67 | Removing a dedicated tunnel deletes the CNAME at each of its hostnames whatever it points at, so a hostname moved to another tunnel stops resolving when the old tunnel is removed (found moving axiom.opute.io in m51) | **Decided (owner, 2026-12-06): "note that if there are any gaps in opute host agent, instead of taking shortcuts, properly address the gaps in host agent by following its architecture guide"** ([`tunnel-teardown-own-cname`](../2026-12-05-tunnel-teardown-own-cname/proposal.md)), Q1–Q3 as recommended: only a CNAME that points at the tunnel being removed, or, with the tunnel gone, at a tunnel that no longer exists; no result or schema change | A hostname moves between tunnels without going down; a CNAME pointing elsewhere survives an unrelated teardown | 0.7.2 again deletes a moved hostname's CNAME when its old tunnel is removed |
| D68 | `start --background` runs the agent as a detached child in the cgroup of whatever started it, so the agent stops when that terminal, login or app ends, and never comes back after a reboot (found m51, installing the agent natively for opute.io) | **Decided (owner, 2026-12-05): "yes go ahead with your proposals"** ([`launcher-service`](../2026-12-06-launcher-service/proposal.md)): the service is the default with a user manager (Q1 A), the token is kept at mode 0600 (Q2 A), Q3–Q7 as recommended (Q6: one unit per runtime directory; Q7: the launcher passes OPUTE_HOST_AGENT_INSTANCE_ROOT, so a canary never touches the user's agent); 0.7.5, launcher only | `opute-host-agent.service` (marker line, `Restart=on-failure`, `WantedBy=default.target`) with `~/.config/opute/launcher/agent.env`; an owned earlier daemon moves into it; no lingering by the launcher, only a hint; process fallback without a user manager; `stop` removes both files; `status` adds `mode` and `startsAtBoot` | `stop` with 0.7.5 removes the unit and the settings file, then 0.7.4 starts as before |
| D69 | `install_virtualization_stack` and `ensure_oci_builder` need passwordless sudo (`sudo -n`), which real users do not have, and since D68 a lingering user's service never gets the new `incus-admin` group, so the README's "log out and back in" no longer works (found preparing opute.io's native host, m52) | **Decided (owner, 2026-12-06): go-ahead to implement and publish** ([`host-setup`](../host-setup/proposal.md)), Q1–Q8 as recommended; Q2 measured that a restarted user service keeps the manager's groups, so the running agent gets the socket by an ACL entry on the live socket instead; 0.8.0 | `host-agent setup --user` (root: Incus with QEMU, `incus-admin`, podman, socket ACL entry); `npx @opute/host-agent setup` runs it with `sudo` in the user's terminal and restarts the service; root installs without sudo; package, socket and stack-absent refusals name `setup` | 0.7.5's launcher and 0.7.4's agent ignore what `setup` left; the packages and membership stay, as after `install_virtualization_stack` |

## 7. Risks this plan specifically mitigates

| Risk | Mitigation in this plan |
| --- | --- |
| "Green but wrong": the harness masks real differences | Typed masks only, shape-checked masks, mutation canaries (§2.5) |
| Hidden side effects on rejected calls | X2 on every PR, and T2 re-runs of rejections (M8.4) |
| Secret leakage via WAL, logs, or errors | X3 canary across every sink, on every PR |
| Catalog revision drift breaks Platform | M3 compares the revision hash, not only tool names |
| Unshimmable effects escape T1 | M0 `effects.json` tags them `T2-only`; the verifier requires T2 evidence for them |
| Go moves during the port | Provenance binding; a stale SHA fails the verifier (D6) |
| Cutover data loss | D1, the M12 forward and rollback rehearsal, and the two-writer lock test |
