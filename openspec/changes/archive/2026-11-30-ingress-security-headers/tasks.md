## 1. Decision

- [x] 1.1 Decide (owner, 2026-11-30): D61. The owner asked to implement the reviewed design; its three calls were decided as recommended: opt-in, HSTS always part of `baseline`, and a non-Traefik class refused.

## 2. Tool

- [x] 2.1 `configure_service_domain`: `securityHeaders` and `contentSecurityPolicy` in the catalog, the agent-labelled Traefik middleware, and every refusal before anything is applied (`clusterops.rs` `security_headers`, `headers_middleware`, `refuse_foreign_middleware`). Tests: `clusterops::tests::baseline_publishes_the_headers_middleware`, `frame_ancestors_is_added_only_when_missing`, `invalid_header_requests_are_refused_before_any_call`, `a_foreign_middleware_is_never_taken_over`.
- [x] 2.2 `none` and `remove_service_domain` delete only the agent's middleware for that Ingress, and a cluster without the Traefik CRD has none (`delete_headers_middleware`). Tests: `none_publishes_the_ingress_and_deletes_only_the_agents_middleware`, `removing_the_domain_deletes_its_middleware`, `a_missing_traefik_crd_is_no_middleware`.
- [x] 2.3 Re-pin the catalog revision in `parity-manifest.json`.

## 3. Evidence

- [x] 3.1 Release candidate `rust-0.5.9-rc2` (`399ca2afc`), after `make fuzz`; rc1 failed m44-r1 (finding F1, `evidence/m44/README.md`).
- [x] 3.2 Journey `m44.headers` (`make_headers.py`, probe `headersprobe.py`). Gate `e2e-headers` passes on m44-r3.
- [x] 3.3 `coverage.json`, `make spec-validate`, `make e2e-test`, `make rust-check`, `make rust-suites`. Archive this change.
