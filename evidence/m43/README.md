# m43: the Go-only tooling is removed

After m42 retired the Go agent (D60), the owner asked to clean up the Python that only served Go. This round
removed code that built, ran or compared Go, and kept everything that still runs.

## Removed (in git history before m43, at `e19f8d155`)

- **12 Go programs:**
  - `tools/catalog-gen`;
  - the oracle programs (`provider-activation-oracle`, `provider-catalog-oracle`, `provider-core-oracle`,
    `cluster-format-oracle/main.go`, `go-regexp-cache`, `go-regexp-data`);
  - `oauth-sdk-client`;
  - the two m5 Go fixtures.
- **`build-go-reference.sh` and `build-go-providers.sh`.**
- **24 modules of the `parity` package:** capture, Go canaries, oracle, catalog-source, the M5 drivers (crash,
  storage-crash, cross-read, migration, shape, secret-sweep, unknown-projection), the M12 drivers (rehearsal, soak),
  the manifest verifier, the T2 oracle and verifier, and the dist, rehearsal and soak verifiers.
- **Their 10 tests, and the 56 top-level M7/M8/M9 scripts:** the domain and T2 scenario generators, the provider
  wire and lifecycle scripts, and the Go table generators.
- **The inputs only they read:** `canaries.json`, `oracles.json`, `oracles-t2.json`, `soak-thresholds.json`,
  `provider-wire/` and `open-divergences/`.
- **The CLI commands** `run`, `verify`, `capture`, `canaries`, `oracle`, `catalog-source`, `manifest`, the M5 and M12
  commands, `t2 run`, `dist release-go` and `dist run`.

## Kept

- **What CI and the journeys run:**
  - the contract runner (`contract`, `rust-canaries`) and the modules it imports (`agent`, `canon`, `runner`,
    `shims`, the stubs);
  - `corpus`;
  - the golden image builders (`t2 golden*`, `dist golden-debian`), because the dev VM is built from `golden-incus`;
  - `t2guest/`, and the scenario, fixture, contract and divergence data they read;
  - the 10 harness tests for these, which all pass.
- **`evidence/cutover/distribution.py`,** which imports `parity.dist`.
- **`cluster-format-oracle/expected.json`,** which a Rust test includes; its README now says the output is frozen.
- **`evidence/e2e/clients/hostagentclient`,** the one Go file left. It is a client of the agent, built on the published
  v0.2.4 client library, and gate `e2e-1` (`e2e1.tutorial-clients`) depends on it.
- **The historical verifiers under `evidence/`.** None of them runs any more: each needs the old binaries or a Go
  build. They stay as written, as part of the evidence record (D27).

Two generated Rust tables (`goerr/printable.rs`, `catalog/schema/regexp_names.rs`) name the commit their generator
was removed at. m41's `checkedBy` entry for "Provider executables are Rust" now cites the M9 receipts
(`evidence/m9/README.md`) instead of the removed `provider_verify.py`.

## Checks

- `make spec-validate` passes, with `check_archive` reporting no problems.
- `make e2e-test`, `make rust-suites` and `make rust-check` pass.
  - The first `rust-check` run had two failures: `console::tests::a_write_waits_for_its_own_answer` ("Text file
    busy") and `fuzzing::tests::replay` (a server-thread panic).
  - Both passed alone and in a full rerun. They are timing races under parallel load, not caused by this change.
- `fuzz/make_seeds.py` writes an unchanged corpus, and `evidence/cutover/distribution.py` still imports.

No product code, spec text, tool or catalog changed.
