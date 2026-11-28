## 1. Restate

- [x] 1.1 Deltas for the 16 specs, each checked against the code:
  - aliases: `crates/host-agent/catalog/neutral-names.json`, `catalog::alias_names`,
    `catalog::tests::alias_arguments_move_renamed_fields`;
  - withdrawn cluster tools (D37): `seam::withdrawn_tools_are_unknown`;
  - built-in families: `builtin::tests::provider_manifests_cannot_name_built_in_families`,
    `builtin::tests::providers_cannot_reach_built_in_families_and_close_leaves_them`;
  - the seam: `seam::seam_verifier`, `seam::recorded_tools_answer_as_recorded`, `crates/host-agent/seam-gaps.json` empty;
  - providers and the release set: `crates/host-agent/src/bin/opute-provider-*.rs`, `tools/release/build-artifacts.sh`;
  - the writer lock: `app::InstanceLock`, journeys `e2e1.two-agents` and `e2e4.cutover`.
- [x] 1.2 `make spec-validate` passes with the change archived.
