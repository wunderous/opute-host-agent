.PHONY: supply-chain fuzz fuzz-seeds reproducible-build spec-validate spec-list rust-check rust-build release-toolchain artifacts parity-test parity-corpus rust-suites e2e-test cutover-readiness e2e-devvm-build e2e-verify parity-contracts parity-rust-canaries

OPENSPEC := npx --yes @fission-ai/openspec@1.13.2

spec-validate:
	$(OPENSPEC) validate --all --strict
	python3 evidence/m36/check_archive.py

spec-list:
	$(OPENSPEC) list --specs
	$(OPENSPEC) list

# --- Rust workspace (M1+).
RUST_BIN := $(CURDIR)/target/release/opute-host-agent

rust-check:
	cargo fmt --all -- --check
	cargo clippy --locked --all-targets -- -D warnings
	cargo test --locked

rust-build:
	cargo build --release --locked

# --- Hardening (m16; evidence/hardening/README.md).
# cargo-deny policy (deny.toml); cargo-deny, cargo-fuzz and cargo-cyclonedx
# are installed under .parity/tools/cargo-m16 locally, by CI in CI.
FUZZ_SECONDS ?= 20

supply-chain:
	cargo deny check

# Every fuzz target for FUZZ_SECONDS each on the stable toolchain; the stable
# replay of seeds and regressions runs in `cargo test` (fuzzing::tests).
fuzz:
	fuzz/run.sh $(FUZZ_SECONDS)

fuzz-seeds:
	python3 fuzz/make_seeds.py

# Two clean, offline, locked builds of the release binary must be equal.
reproducible-build:
	tools/release/reproducible-build.sh

# --- Release set (M10): Go's names, gzip and SHA256SUMS; see tools/release.
VERSION ?= 0.2.4

release-toolchain:
	tools/release/setup-toolchain.sh

artifacts:
	VERSION=$(VERSION) DIST=$(CURDIR)/dist tools/release/build-artifacts.sh

# --- Parity harness (M0). Python 3.11 stdlib only.
# The Go agent is retired (D60). The targets that built or ran Go v0.2.4 are removed: go-reference,
# go-providers, parity-capture, parity-go-vs-go, parity-go-vs-rust, parity-canaries, parity-oracles,
# parity-manifest, parity-verify*, catalog-source, parity-m0..m6 and parity-ci. Their evidence under
# evidence/ is the historical record and is not rerun (D27). The Rust-only suites below remain.
PARITY := cd tools/parity && python3 -m parity

parity-test:
	cd tools/parity && python3 -m unittest discover -s tests

# Declared divergences (decisions D8, D10, D11, D12): the Rust contract suites, and
# patched Rust builds that must turn them red.
CONTRACT_SUITES := oauth-issuance standalone-read-only-gate reject-without-audit-writes refuse-before-operation-record

parity-contracts:
	for s in $(CONTRACT_SUITES); do \
		(rm -rf evidence/current/contracts/$$s && \
		$(PARITY) contract --impl rust=$(RUST_BIN) --suite $$s --out $(CURDIR)/evidence/current/contracts/$$s) || exit 1; \
	done

parity-rust-canaries:
	$(PARITY) rust-canaries --rust $(RUST_BIN) --out $(CURDIR)/evidence/current/rust-canaries.json

# Regenerate scenarios/wire.json from parity/corpus.py (the harness tests fail
# when the committed corpus is stale).
parity-corpus:
	$(PARITY) corpus

# CI (D27): the Rust-only suites. The harness unit tests, then every contract
# suite against a freshly built Rust binary, then the e2e-0 gate re-derived
# from its committed receipts. The canaries
# (parity-rust-canaries) are a slower local suite.
RUST_SUITES := $(CONTRACT_SUITES) evidence-redaction

rust-suites: parity-test e2e-test rust-build
	for s in $(RUST_SUITES); do ($(PARITY) contract --impl rust=$(RUST_BIN) --suite $$s) || exit 1; done
	python3 evidence/e2e/verify.py --gate e2e-0 > /dev/null

# --- E2E dev VM and journeys (e2e-0; evidence/e2e/README.md).
E2E := python3 evidence/e2e
E2E_PARITY := $(shell git rev-parse --path-format=absolute --git-common-dir | xargs dirname)/.parity
E2E_RELEASE ?= $(E2E_PARITY)/e2e/release/rust
E2E_GATE ?= e2e-0

e2e-test:
	python3 -m unittest discover -s evidence/e2e/tests
	python3 evidence/e2e/outcomes.py --check
	python3 -m unittest discover -s evidence/cutover/tests

# Cutover readiness from committed evidence only (D28): every item passed,
# unverified (with its question) or blocked (with its owner); a missing,
# stale or tampered item fails.
cutover-readiness:
	python3 evidence/cutover/readiness.py

# One command: the Rust release set, then the VM (needs the dev-vm lease).
e2e-devvm-build:
	SETUP=$(E2E_PARITY)/setup DIST=$(E2E_RELEASE) tools/release/build-artifacts.sh
	$(E2E)/devvm/devvm.py build --rust-release $(E2E_RELEASE)

e2e-verify:
	$(E2E)/verify.py --gate $(E2E_GATE)
