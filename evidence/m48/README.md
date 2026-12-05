# m48: restore providers that start after the agent (D64)

The owner chose "the provider reconnect fix as m48" on 2026-12-03, which accepted the
[`restore-late-providers`](../../openspec/changes/archive/2026-12-03-restore-late-providers/proposal.md) plan as D64,
with Q1–Q4 as recommended. The same round wrote the troubleshooting page asked for in
[#80](https://github.com/wunderous/opute-host-agent/issues/80).

## What changed

- **Late restore.** An agent reconnects its durable active provider generations as it starts. Until now a provider
  that wasn't answering then stayed unpublished until the agent restarted again (m47-r2). Now a restore that fails
  because the provider isn't answering (`provider_connect`, `manifest_fetch`) is retried in the background, with
  waits doubling from 1 s to 30 s. Retrying ends when the generation is restored, when it stops being its provider's
  active generation, or when the agent stops. Every other failure is logged as before and not retried.
- **One transition at a time.** Activation and a late restore take one lock, and a late restore first checks that its
  generation is still active and not mounted. Stopping the agent waits for an attempt in progress, then ends the
  retry.
- **Logs.** `provider generation restore pending; retrying until the provider answers` at the first failure, and
  `provider generation restored` on success.
- **Troubleshooting.** [`docs/troubleshooting.md`](../../docs/troubleshooting.md) gives each common refusal's exact
  text, taken from the code, launcher and recorded runs, with the command that fixes it. The README links it.

No tool, field, schema, default or durable record changed, so the catalog revisions are unchanged.

## Evidence

- **Unit tests.** `provider::runtime::tests::a_provider_that_starts_after_the_agent_is_restored` serves the real
  host-platform provider only after the agent has started and failed to reach it, and checks the generation is
  mounted and its tools are in the catalog without a restart.
  `closing_ends_a_pending_restore` checks that stopping the agent ends a retry whose provider never answers.
- **Repo checks.** `make fuzz`, `rust-check`, `rust-suites`, `e2e-test` and `spec-validate` pass.
- **Gate `e2e-late-provider`, run `m48-r1`.** The candidate is `rust-0.7.1-rc1`, built from `33fa7d342`. The journey
  `m48.late-provider` ran in 5 min 18 s:
  - The dev VM was built from the candidate. e2e-7's public site came up at `e2e-c11-m48-r1.opute.io`, and its
    tunnel probed `routed: true`.
  - Both providers stopped and the agent restarted. It answered `/health`, logged 2 restores as pending, and listed
    139 tools, none of the providers'.
  - The providers started. 4.4 s later the agent listed 189 tools, including the tunneling probe. It had logged 2
    restores, and it was still the same process.
  - The tunnel made before the restart still probed `routed: true`.
  - The rest of e2e-7 ran on the restored providers: the recipe ran again, a pod was deleted and came back, the page
    served, and the teardown recipe removed the CNAME, the tunnel and the guest.

## Upgrade and rollback

0.7.1 reads the same durable generations as 0.7.0 and writes nothing new, so upgrading needs nothing and rolling back
to 0.7.0 is safe. 0.7.0 again restores only providers that answer as it starts.

## Release and the production sites (2026-12-04)

- **GitHub release v0.7.1.** The nine verified files of `rust-0.7.1-rc1`, targeting `33fa7d342`. A fresh download
  checks against `SHA256SUMS`.
- **wunderous/host-agents#64.** Merged as `e4c9b92e`: `release/v0.7.1.json`, the launcher at 0.7.1, and the 0.7.1
  catalog as a preview (its revision is unchanged from 0.7.0). Tag `v0.7.1` is on that commit. Publish run
  47303392841 put npm `latest` at 0.7.1, and its read-only canary passed all seven checks.
- **MCP Registry.** Run 47303824199 lists 0.7.1 as latest.
- **wunderous/host-agents#65.** Merged as `192f6ed9`: the site is promoted to the verified 0.7.1 catalog. "Publish
  site image" run 47304067619 succeeded.
- **Site VM.** Rebuilt on 0.7.1 with `site-restore.py --sha 192f6ed9…`. The sites were down from 09:11:39Z to
  09:17:08Z, 329 s in all. The 0.7.0 VM is kept in `.parity/retired/site-vm-0.7.0`.
  - www.opute.io, opute.io and minimal.opute.io answer 200, and the docs serve the 0.7.1 catalog.
  - The opute.io CAA records (letsencrypt.org, pki.goog, ssl.com) and the apex mail records are unchanged.
