# m41: every requirement has evidence

Goal (2026-11-29, after the owner's "write and complete the next goal and milestone"): `check_archive.py` reported
27 of 136 requirements with neither a journey nor a named test. Each one now has evidence that was read against its own
text, and the count is 0. No product defect was found, and no spec text changed.

## What counts, and the check

`evidence/m36/check_archive.py` counts four kinds of evidence:
- a journey;
- a Rust test, in `namedTests` or named by the change's tasks;
- **new:** a contract scenario that `make rust-suites` runs (`tools/parity/contracts/*.json`, which already named the
  requirement each scenario proves);
- **new:** a `checkedBy` entry, for a check that is none of these: the release build, or a test in
  `wunderous/host-agents`. A `repo:` file it names must exist.

`contractReferences` maps a scenario to a further requirement it proves. A contract that cites a requirement's old
name uses `journeyReferences`, as journeys do. Before m41, two oauth scenarios cited "Provisioned credentials for
built-in machine clients"; they are now listed with `e2e1.auth`.

Result: `withoutJourneyOrNamedTest: 0`. `withoutJourney` went from 51 to 48 (contract scenarios now count beside
journeys), with no problems.

## The 27 requirements

The verdicts:
- **named:** an existing test proves it;
- **written:** a new test, checked by removing the behavior;
- **extended:** an existing test was widened;
- **contract** or **check:** see above.

| Spec :: requirement | Evidence | Verdict |
| --- | --- | --- |
| atomic-provider-publication :: Failed provider publication preserves prior family owners | `rejected_candidate_keeps_family_owner_and_valid_one_displaces_it`. It covers both scenarios, across the registry, catalog and wire snapshots, the capability binding and the remembered manifest. | named |
| atomic-provider-publication :: Successful publication retains existing exclusivity and affinity | `accepted_call_finishes_on_predecessor_while_new_calls_use_replacement` covers the scenario. The rollback rule had no test: `a_failed_activation_restores_the_family_owner_it_displaced`, which fails without `restore_owners` in `Activation::rollback`. | named + written |
| audit-retention :: Finished operations follow the audit after their task's TTL | `audit_rows_are_pruned_by_age_and_count_but_never_while_referenced`, extended: an operation an active capability names is kept (fails without that exclusion), and plan runs and active capabilities are not pruned. | extended |
| bound-relay-request-body :: A provider's MCP request body is read only up to its limit | `providers::tests::oversized_provider_bodies_are_refused_without_reading_them` | named |
| capability-seam :: Every capability has three verified roles | `seam_verifier`, `an_operation_without_a_definition_is_refused_and_nothing_stays_mounted` | named |
| capability-seam :: Built-in and external capabilities follow one architecture | `a_failed_mount_disposes_what_was_mounted`, `dependencies_resolve_in_mount_order_and_disposal_reverses_it`, `providers_cannot_reach_built_in_families_and_close_leaves_them`. "Shutdown with work in flight" is the composition root's order in `app.rs` (task workers join, then `builtin::dispose`); the last test proves the provider close leaves the built-in services to it. | named |
| capability-seam :: Provider families cannot reach built-in families | `provider_manifests_cannot_name_built_in_families`, `providers_cannot_reach_built_in_families_and_close_leaves_them` | named |
| capability-seam :: The rule applies from decision D14, with delivered capabilities revised before M8 | `seam_verifier` (its gap list `seam-gaps.json` is `[]`) | named |
| capability-seam :: Moving onto the seam changes no observable contract | `seam_verifier`, `recorded_tools_answer_as_recorded`, `catalog::tests::revisions_match_manifest` | named |
| cloudflare-null-arguments :: Null arguments to a host-tunnel operation are refused without ending the provider | `null_host_tunnel_arguments_are_refused` (three operations in turn on one dispatch) | named |
| core-http-proxy :: Core HTTP clients honour the proxy environment | `the_http_probe_goes_through_the_environment_proxy`, `no_proxy_follows_gos_rules` (one row for each NO_PROXY scenario and for loopback), and `the_metadata_fetch_connects_only_to_the_vetted_address` (never proxied). Every other named client builds through `providers::env_proxy`. | named |
| evidence-redaction :: Two named projections, chosen by destination, not a mode flag | `redaction_for_delivery_passes_through_unmarked_content`, `restore_completed_task_preserves_result` (a task's result after a restart), `only_the_durable_row_loses_what_no_schema_names` | named + written |
| evidence-redaction :: Durable projection fails closed on unmarked content | contract `evidence-redaction` (four scenarios), and `only_the_durable_row_loses_what_no_schema_names`, which fails if the row is recorded with the delivery projection | contract + written |
| evidence-redaction :: Redaction changes only what is stored | `only_the_durable_row_loses_what_no_schema_names`: through dispatch, the caller gets every value and the durable row gets markers | written |
| host-artifacts :: Artifact downloads are limited by progress and total time | The three download tests (progress, stall, total), with short limits, plus `the_shipped_download_limits_are_the_specs` (300 s, one hour) | named + written |
| k3s-join-material :: Sealed join material opens under every AES key size | `an_aes192_join_key_unseals` (AES-192 and a tampered envelope); `join_material_keys_open_by_size` (AES-128 opens, a 20-byte key is refused with `crypto/aes: invalid key size 20`); AES-256 by `sealed_join_material_round_trips_only_to_the_receiver_key` | named + written |
| launcher-workload-slice :: The launcher provides the workload slice for mutations | One `wunderous/host-agents` test per scenario: `npm/local-host-agent/index.test.js` | check |
| provider-executables :: Provider executables are Rust | The providers are bins of this crate (`crates/host-agent/src/bin/`). The M9 receipts (`provider_verify.py`, D26) recorded each provider's served contract. | check |
| provider-executables :: The release set needs no Go toolchain | `make reproducible-build` (CI) now builds every executable twice with `go` and `gofmt` shimmed to fail, and fails if either ran (`goInvoked`). `build-artifacts.sh` uses cargo alone, and `rust-0.5.8-rc1` was built with no `go` on PATH. | check |
| provider-input-refusal :: Null provider input-request entries are refused without a panic | `proposed_null_input_request_refusal_preserves_decoder` | named |
| refuse-before-operation-record :: Task-aware calls refused at admission leave no durable record | Contract `refuse-before-operation-record` (three scenarios: rows, command trace, restart) | contract |
| refuse-before-operation-record :: A refused task completes with its refusal | The same scenarios assert `tasks/get` reports `completed` with `isError` and the typed code (`contractReferences`) | contract |
| resource-id-unicode-whitespace :: A printed resource URI parses back to itself | `resource_ids_with_unicode_whitespace_are_refused`, `accepted_resource_uris_round_trip` (property) | named |
| runtime-activation :: An activation probe is admitted under its run | `cli_operations::openai_chat_activation_probes_under_the_run` (the real binary) | named |
| tailscale-ha-endpoint :: Removing an unknown HA endpoint names no target | `removing_an_unknown_ha_endpoint_names_no_target`; the known-reference scenario had no test: `removing_a_known_ha_endpoint_names_its_target` | named + written |
| unadmitted-callback-task-record :: An unadmitted callback task keeps no durable record | `an_unadmitted_task_leaves_no_durable_record`. A cancelled task with no admitted operation writes no snapshot and is unknown after a restart, while an admitted one is kept. It fails without the guard in `persist_task`. The Go/Rust scenario that proved D18 no longer runs (D27). | written |
| zstd-corrupt-block-error-text :: A corrupt zstd block fails with the decoder's own text | `zstd_faults_fail_with_the_recorded_text`: a Huffman table of zero weights yields `zstd: …`, which `extract_host_archive` prefixes; a bad magic, a truncated frame and a truncated skippable frame give the recorded text | written |

Each written test was checked by removing the behavior it proves (the call, guard or exclusion), never by stashing,
and each one failed without it.

## Checks

- `make rust-check`, `make rust-suites`, `make e2e-test` and `make spec-validate` pass.
- `make reproducible-build` passes with `goInvoked: false`.
- No product code changed, so no release candidate or journey was needed.

## Not changed

- No spec text, tool, default or catalog entry.
- Committed journeys, contracts and receipts stay as recorded.
