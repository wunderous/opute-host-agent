# Parity harness

> **Since D60 (2026-11-29) the Go agent is retired.** m43 removed the code that
> built, ran or compared Go: the Go helper programs, the capture, canary,
> oracle, catalog-source, M5 and M12 drivers, the T1/T2 Go-vs-Rust runs, the
> M7/M9 provider scripts and their tests. They are in git history before
> m43. The committed m0–m12b evidence is the historical record (D27); its
> verifiers under `evidence/` are kept as written and no longer run. What
> remains is Rust-only: `make parity-test`, `make parity-contracts`,
> `make parity-rust-canaries`, `make rust-suites`, and the golden VM images
> (`python3 -m parity t2 golden*`, `dist golden-debian`) the dev VM is built
> from.

The M0 differential harness from
[milestones.md](../../openspec/changes/archive/2026-11-29-reimplement-host-agent-in-rust/milestones.md) §2.
It runs the same versioned scenario against two Host Agent binaries, each in
its own sandbox, and compares what a client, an operator, or the host could
observe. It is Python 3.11 standard library only, so it does not depend on
the Rust workspace that M1 creates.

```text
scenario ─┬─► side a: binary + sandbox (own ID/port/token/state, shims) ─┐
          └─► side b: binary + sandbox (own ID/port/token/state, shims) ─┤
                                                                         ▼
       substitute run variables → parse embedded JSON → sets → typed masks → diff
                                                                         ▼
              evidence bundle (raw .json.gz, diff, iterations, hashes) → verifier
```

## Commands

```sh
make parity-test             # harness unit tests
make parity-contracts        # Rust contract suites for declared divergences and decisions
make parity-rust-canaries    # patched Rust builds that must turn a contract red
make rust-suites             # CI: the harness tests, every contract suite, the e2e-0 gate
make parity-corpus           # regenerate scenarios/wire.json from parity/corpus.py
```

## Layout

| Path | What it is |
| --- | --- |
| `parity/agent.py` | Sandbox, CLI runner, server lifecycle, raw HTTP/MCP 2026-07-28 client |
| `parity/shims.py` | Recording shims for host tools (argv, stdin hash, matched rule) |
| `parity/canon.py` | Run-variable substitution, embedded JSON, declared sets, typed masks, diff |
| `parity/runner.py` | Scenario execution, twin comparison, evidence bundles |
| `scenarios/*.json` | Versioned scenarios (the contract suites and the wire corpus read them) |
| `fixtures/shims/*.json` | Scripted host-tool responses |
| `divergences.json` | Declared divergences: approved Go-vs-Rust differences, by id |
| `parity/contract.py` | Single-implementation contract suites and Rust canaries |
| `parity/t2.py`, `t2guest/` | T2: disposable twin VMs, guest driver and effect snapshot |
| `scenarios-t2/*.json` | T2 scenarios as M8 ran them |
| `contracts/*.json` | Contract suites; each names its decision and spec |
| `rust-canaries.json` | Rust source patches and the contract scenario each must turn red |

## Comparison rules

- **Required outcomes.** Scenario `expectations` assert exact JSON values
  before comparison and divergence projection. They can be restricted to
  `implementations: ["go"]` or `["rust"]` where an approved contract differs.
  Missing fields and wrong JSON types fail, even when both agents return
  the same response. A failed startup or an unmet polling deadline also
  fails. Captured task handles are mandatory unless a follow-up explicitly
  guards them with `requires`; that guard permits synchronous refusal.
- **Port ownership.** Dynamically allocated ports retain an OS file lease
  in `~/.cache/opute-parity/ports` until their sandbox or HTTP stub closes.
  The lease covers allocation before bind across independent harness
  processes; fixed-port scenarios retain their existing exclusive lease.
- **Reference failures.** Inventory capture records execution errors in
  `baseline/inventory/runtime-gaps.json`, with an owner and the exact error.
  They remain inventory gaps, and the corresponding parity scenario fails.
- **Run variables.** Each side's agent ID, port, token, sandbox path, and the
  ADR 0012 tool-name prefix derived from its ID are replaced by `${NAME}` by
  exact literal substitution. The harness derives the prefix itself, so a
  Rust implementation that derives it differently shows up as a diff.
- **Sets.** An array is compared as a set only when a scenario declares it,
  with a note saying why order is not contract (see finding F-2).
- **Typed masks.** A mask names an exact path, a type (`rfc3339`, `uuid`,
  `non-negative-int`, `number`, ...) and a reason. A value of the wrong type,
  or a mask path that matches nothing, is a violation and fails the scenario.
  Regex masks over payloads do not exist.
- **Declared divergences.** An approved, intentional difference (a decision
  in the milestones table, registered under `decisions` in
  `parity-manifest.json`) is defined once in `divergences.json` and named by
  id in a scenario's `compare.divergences`. Each rule drops the same content
  from both sides before the diff (list items by field, object keys, or log
  lines), and only between Go and a Rust build, never Go vs Go. A rule that
  drops identical content on both sides is **stale** and fails the scenario,
  so declarations are removed as soon as they stop hiding a difference. The
  verifier rejects a divergence that cites an unapproved decision, or one
  that is declared but not recorded.
- **Contract suites.** A divergence still needs an oracle. A contract suite
  runs against one implementation and asserts the specified outcome (status,
  headers, JSON fields, CLI exit, file modes, store rows, log content).
  Steps can `capture` values such as a provisioned secret or a user code;
  an expectation that names an undefined variable fails. Rust canaries
  prove each scenario can fail: every patch must turn its named scenario
  red, and only its declared co-failures with it, while the unpatched build
  stays green.
- **Harness hash.** `agent`, `canon`, `runner`, `shims`, the fixtures and
  `divergences.json` are hashed into every bundle. Contract evidence is
  keyed to `contract.py`, `agent.py` and the suite file. Changing them invalidates existing evidence.
- **Status is derived.** The verifier recomputes every status from the hashed
  diff and iteration files. A summary's own `status` field is never trusted.

## Golden images

`python3 -m parity t2 golden` builds one golden qcow2, once, from the
gpg-verified Ubuntu cloud image (timers and housekeeping disabled, recorded in
`.parity/t2/golden.json`); `golden-incus`, `golden-k3s`, `golden-oci` and
`golden-postgres` are overlays of it. The E2E dev VM is an overlay of
`golden-incus` (`evidence/e2e/devvm/devvm.py`). `t2guest/snapshot.py` is the
effect snapshot the journeys use.
