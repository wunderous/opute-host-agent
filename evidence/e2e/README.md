# E2E dev VM and journey harness (e2e-0)

Since decision D27 the Rust Host Agent is judged against its spec, not
against Go. The goals e2e-1 to e2e-5 prove the spec on a production-like
host: this dev VM. This directory holds the VM tooling, the journey runner,
the verifier and the committed receipts.

| Path | What it is |
| --- | --- |
| `devvm/devvm.py` | lease, build, start, stop, restore, ssh, state |
| `devvm/guest/state.py` | the VM state document (the T2 snapshot plus the dev VM's roots and the `opute-e2e` project) |
| `run.py` | runs one journey once and writes its receipt |
| `verify.py` | re-derives a gate from the committed receipts |
| `journeys/` | journey definitions |
| `gates.json` | which run and journeys each gate requires, and their expected verdicts |
| `runs/<run>/<journey>/` | receipts (committed) |
| `tests/` | offline harness tests (`make e2e-test`, in CI) |
| `mcpwire.py` | the MCP/HTTP client, used on the host and copied into the guest |
| `guest-tools/e2etool.py` | guest helpers: transient agents under `/tmp/e2e-agents`, read-only database probes, the documented IDE config, a slow endpoint |
| `clients/hostagentclient/` | the e2e-1 client on the published Go library `pkg/hostagentclient` (built offline by `build.sh`) |
| `journeys/make_e2e1.py` | writes the e2e-1 journeys, with their hash pins |
| `journeys/make_e2e3a.py` | writes the e2e-3a (HA k3s) journeys, with their hash pins |
| `journeys/make_e2e4a.py` | writes the e2e-4a journeys (gates e2e-2, e2e-3 and e2e-4), with their hash pins |
| `journeys/make_mutations.py` | writes the per-client mutation authority journey (gate e2e-mutations, D55), with its hash pins |
| `journeys/make_auth.py` | writes the auth journeys (gate e2e-auth, m37): OAuth issuance, its migration from a Go store, and the relay token and self-probe secrets |
| `guest-tools/authprobe.py` | the OAuth client and operator for the auth journeys; it keeps every value it handles in a root-only directory and prints none |
| `journeys/make_auth2.py` | writes the operator-audit journey (gate e2e-auth-2, m40): every operator OAuth decision in the agent's journal (D58) |
| `guest-tools/authprobe2.py` | extends `authprobe.py`, which gate e2e-auth pins, with one operator command, the `operator_audit` rows and the operator lines in the journal |
| `journeys/inputs/` | hash-pinned journey inputs kept in the repository: the M9 k3s activation recipe; the cross-domain recipe; the opute-site-deploy recipe variants and workload manifest; the OpenAI-compatible test fixture |
| `../gaps/e2e-4a.json` | the gaps the e2e-4a journeys hit, each with its step, tool, Go handler and remedy |

## The VM

One qemu/KVM VM, run as the user. It needs no root and no sudo on the host,
and changes nothing on the host outside `.parity/` in the main checkout.
- **Resources:** 8 vCPU, 16 GiB of memory and a 100 GiB disk.
- **Disk:** `.parity/e2e/devvm/base.qcow2` is a new overlay on the pinned
  `golden-incus`. The golden is checked against its record and never
  written.
- **Ports:** SSH is forwarded to `127.0.0.1:42222` and the agent's MCP port
  to `127.0.0.1:43014`. Nothing else is reachable.
- **Incus:** storage pool `opute-e2e` (btrfs, 60 GiB), bridge `opute-e2e0`
  (10.0.120.1/24) and project `opute-e2e`, whose default profile uses both.
  Every E2E guest goes in that project and is named `e2e-*`.
- **The agent:** the Rust release binary from the local release set, after
  checking it against SHA256SUMS. It is installed production-style:
  - the user `opute`;
  - Go's recorded `deploy/opute-bootstrap-mcp.service` as the system unit,
    and Go's `deploy/opute-host-agent-sudoers`. Both are checked against
    `baseline/inventory/distribution.json`;
  - `/etc/opute/host-agent.env` (root:opute, 0640), loaded through the
    drop-in `e2e.conf`. It holds the test identity `e2e-devvm-agent` and a
    generated test token.
- **Go:** the published Go v0.2.4 release set
  (`.parity/releases/go-published-v0.2.4`, refused unless its SHA256SUMS
  hash is `baseline/source-lock.json`'s) is in
  `/opt/opute-e2e/releases/go/v0.2.4`. It is only the migration source for
  e2e-1 journey 8 and e2e-4, and is not installed.
- **The token:** it exists only in `.parity/e2e/devvm/token` (0600) and in
  the guest's env file. The runner redacts it from every record and refuses
  to write a receipt that carries it.

## The lease, and the T2 resource rule

The dev VM and the T2 twins share this host's memory:
- the dev VM takes 16 GiB;
- the T2 twins have a 20 GiB budget;
- the host has 30 GiB.

They therefore share one lease, `.parity/t2/dev-vm.lease.json`:
- **acquire:** `devvm.py lease acquire --holder NAME [--hours H]` (at most
  12 h). It refuses while any T2 twin is running, or while another holder
  has the lease;
- **effect on T2:** while the lease is held and unexpired, `Twin` in
  `tools/parity/parity/t2.py` refuses to start a twin;
- **enforcement:** every `devvm.py` command except `lease`, and `run.py`,
  refuse to run without the lease;
- **release:** `devvm.py lease release --holder NAME` once the VM is
  stopped.

## Build, run, restore

```bash
python3 evidence/e2e/devvm/devvm.py lease acquire --holder my-session
```

```bash
make e2e-devvm-build
```

`make e2e-devvm-build` is the one build command. It first builds the Rust
release set (`tools/release/build-artifacts.sh`, under `.parity/e2e/release`),
then the VM:
- it boots the new overlay and runs the provisioning recipe (`PROVISION` in
  `devvm.py`; each command is logged with its exit status);
- it reboots once and records `baseline.json`: the guest state, the agent's
  `/health`, the unit and the `tools/list` hash;
- it powers off and makes `base.qcow2` read-only. That file is the snapshot.

`build.json` records the golden, the release and deploy hashes, the recipe
log, the baseline hash and the timings. It holds no secret. A built VM is
never rebuilt in place.

A new release needs a new VM. e2e-4a ported Rust capabilities, so it moved
the e2e-3a VM's files aside (`.parity/e2e/devvm-prev-e2e3a/`, kept) and
built a new VM on a release set built from its branch
(`.parity/e2e/release/rust-e2e4a`, with `DIST` set for
`build-artifacts.sh`). A fix found by its drafts (a cancelled plan run kept
`cancelled`) needed one more release set, `rust-e2e4a-2`, and VM; the
draft VM's files are kept in `.parity/e2e/devvm-prev-e2e4a-draft/`. Earlier gates are unaffected: `verify.py` judges
committed receipts only.

```bash
python3 evidence/e2e/devvm/devvm.py start
```

`start` boots `run.qcow2`, an overlay of the snapshot. Its companions:
- `devvm.py status`;
- `devvm.py ssh -- CMD`;
- `devvm.py stop`.

```bash
python3 evidence/e2e/devvm/devvm.py restore --check
```

`restore` discards `run.qcow2`, recreates it from the snapshot and boots
it. With `--check`, it compares the restored state, `/health` and
`tools/list` with the baseline.

## Journeys

A journey declares:
- **inputs:** what it starts from;
- **requirements:** the spec requirements it checks. Each has a pass
  condition: assertions over recorded steps. A requirement with no
  assertion is refused;
- **effects:** the state-diff paths it may change (`allow`), and what may
  remain after cleanup (`persist`);
- **steps:**
  - `mcp`: a JSON-RPC request to the forwarded agent, to a guest port
    (`port`), or to a self-check stub. It accepts `capture`, `until`
    polling (the path's value `in` a list, or a string that `matches`), `retryOn` (admission codes waited out per `retryAfterMs`,
    up to `retryTimeout`, default 120 s), `auth` (`token`, `none`, `var:`, `secret:` or `literal:`),
    `meta` and `modern: false` for a legacy client;
  - `http`: a plain HTTP request, such as the OAuth endpoints;
  - `health`;
  - `guest`: a root shell command. JSON stdout is recorded as `json`, and
    `schemaResults` validates a client's reported structured results;
  - `copy`: a hash-pinned `inputs.files` entry into the VM;
  - `restore`.

  `${NAME}` expands a captured value, `${SECRET:name}` a per-run random
  secret, and `${TOKEN}` the agent's token. All three are redacted from
  every record. A captured value marked `secret` is redacted too. Text a
  journey must pass through verbatim (a recipe with its own `${...}`) goes
  in as a `copy` input, never inline;
- **schema:** every MCP response is checked against the `tools/list` its
  target published earlier in the run, so a journey lists an agent's tools
  again after a provider install changes them;
- **cleanup:** the steps that undo it;
- **maxMinutes:** at most 30.

```bash
python3 evidence/e2e/run.py JOURNEY --run RUN_ID
```

Each journey runs once. The runner refuses an existing receipt directory.
It records:
- the transcript;
- the VM state before, after and after cleanup;
- a result per requirement;
- the schema validation of every MCP response. The JSON-RPC envelope is
  checked, and a `tools/call` result is checked against the `outputSchema`
  published by the same session's `tools/list`. An unsupported schema
  keyword fails closed;
- the effects diff: changes outside `allow` fail the journey, and residue
  after cleanup outside `persist` fails it too;
- the timings.

A requirement whose outcome depends on an open owner question
(`openspec/changes/archive/2026-11-07-rust-spec-authority/questions.md`) names it in
`openQuestion`. Its assertions are recorded as observations, and its outcome
is `unverified`, never a pass or a fail. Every journey starts from the
snapshot, through a checked restore in preflight.

A journey fails on any of: `pass-condition`, `schema`, `undeclared-effect`,
`cleanup-residue`, `harness-error`, `time-limit`, `unchecked-outcome`,
`unconfirmed-effect`, `unused-allowance` or `broad-allowance`.

**Outcomes (m22).** Every `tools/call` and `tasks/get` step must have its
outcome decided by an assertion. A deciding assertion is on `isError`, on
the result's content or `structuredContent`, on a task's own result, on a
JSON-RPC error, or on a task status other than `completed`. A task launch
is judged at the later call or poll that uses its captured id. A journey
fails with `unchecked-outcome` when:
- a step has no assertion that decides its outcome; or
- a step returns `isError: true`, a task result with `isError: true`, a
  failed task or a JSON-RPC error, and no assertion of that step expects it.
  To expect it, assert `isError: true`, the JSON-RPC error or the `failed`
  status, and assert the exact error text.

A step may opt out only with `expectAnyOutcome` set to its reason.
`python3 evidence/e2e/outcomes.py --check` lists the steps the rule flags
in the committed journeys. `make e2e-test` requires none.

**Effects (m23).** A step is a mutation when its tool's
`_meta.capability.effect`, as the run's own `tools/list` publishes it, is
`mutation`, `destructive` or `credential_bearing`. A task's effect is
judged at its first poll; a re-read of the same task is not a mutation.
When a journey expects a mutation step to succeed, a later step must name
it in `confirms` and check the effect with its own assertions. That later
step is a guest command, an HTTP request, a `fetch`, or a call of a tool
whose effect is `read`. Otherwise the journey fails with
`unconfirmed-effect`. A step that expects a failure, or a task status other
than `completed`, needs no confirmation.

A step may opt out only with `effectUnobservable` set to its reason: a dry
run, a probe that changes nothing, a command that only prints or sleeps, or
a read through a general command tool. `outcomes.py` lists the unconfirmed
steps too, from the effects in the gates' committed runs.

**Allowances (m24).** An effects pattern must name a change the journey
makes. A journey fails with `unused-allowance` when an `allow` pattern
matches no path its run changed, or a `persist` pattern matches no residue
after cleanup. It fails with `broad-allowance` when a pattern's literal
part, before its first wildcard, stops at a `/` or names less than an
object: under `files//`, the first two path components; elsewhere, a kind,
its group and an object (`system/units/<unit>`). A pattern whose match
depends on the host goes in `effects.optional`, a map from the `allow`
pattern to its reason; an optional pattern is exempt from both checks, and
the lint refuses an empty reason. `outcomes.py` lists unused and broad
patterns from the gates' committed states.

```bash
make e2e-verify E2E_GATE=e2e-0
```

`verify.py` re-derives a gate from the committed receipts. It checks every
file against `receipt.json` and the journey against the committed one. It
recomputes `results.json` from the transcript and the states, and requires
the verdict `gates.json` expects. A missing, altered or token-bearing
receipt fails. The gates e2e-1 to e2e-5 stay blocked until their goals
record runs.

## Host state observed by journey checks

m25 extends the file snapshots to every home under `/home`, `/root`,
`/srv`, `/tmp`, `/var/tmp`, `/var/spool`, and `/var/lib`. They include
file metadata and regular-file hashes. The runtime snapshot also records
process identities and counts, TCP listeners and UDP sockets outside the
ephemeral range, stable sysctl values, kernel modules, mounts visible to
the observer, routes, links, and the `opute` user manager.

Each observation in these runtime categories has its own effects path,
such as `modules/veth` or `sockets/tcp 127.0.0.1:4320 opute-provider-`.
The same allowance and cleanup rules apply to these paths. The inventory
and exclusions are recorded in [the m25 evidence](../m25/README.md).
The e2e-0 probes for the newly observed effects expect exactly
`undeclared-effect`.

## The e2e-0 self-checks

The run `e2e-0-r4` proves the harness can pass and fail (r3 ran on the
first harness; r4 reran it after e2e-1 extended the runner):

| Journey | Expected |
| --- | --- |
| `selfcheck.noop` (authenticated read-only first call) | pass |
| `selfcheck.declared-effect` | pass |
| `selfcheck.undeclared-effect` | fail: `undeclared-effect` |
| `selfcheck.broken-pass` | fail: `pass-condition` |
| `selfcheck.schema-violation` (a loopback stub declared as input) | fail: `schema` |
| `selfcheck.unchecked-outcome` (a stub answers `isError: true`; only its text is asserted) | fail: `unchecked-outcome` |
| `selfcheck.unconfirmed-effect` (a stub mutation answers success; nothing confirms it) | fail: `unconfirmed-effect` |
| `selfcheck.empty-confirmation` (the same stub; a guest step confirms it and finds nothing) | fail: `pass-condition` |
| `selfcheck.unused-allowance` (allows a file it never writes) | fail: `unused-allowance` |
| `selfcheck.broad-allowance` (allows `files//etc*` for one file) | fail: `broad-allowance` |
| `selfcheck.restore` (a change, then restore) | pass, with the restored state equal to the baseline |
| `selfcheck.step-kinds` (copy, secrets, http, guest-port mcp, polling, captures) | pass |

## Rules

These come from the e2e goals:
- **Authority:** specs are the authority.
- **Each kind of gap has one remedy:**

  | Gap | Remedy |
  | --- | --- |
  | Rust spec violation | fix it with a failing-first test |
  | Unclear spec | an OpenSpec proposal and an owner question |
  | Harness defect | fix it, and retire the bad run under `.parity/retired/` with its cause |
  | Missing runner or account | an owned gap |

- **Runs:** each journey runs once, and no step runs over 30 minutes.
- **Credentials:** test credentials only.
- **Out of bounds:** no production host, Platform, tunnel, DNS, registry or
  identity.
