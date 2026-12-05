# m49: axiom.opute.io, and reruns after a partial run (D65)

On 2026-12-04 the owner asked for minimal.opute.io to welcome Axiom users, then for a page at axiom.opute.io saying
"Welcome to Axiom!", with minimal.opute.io kept as it is. The owner also asked that any gap found in the Host Agent or
the recipe executor during the deployment be addressed, committed, merged and published. One was found in the
executor and recorded as D65 ([`rerun-after-partial-run`](../../openspec/changes/archive/2026-12-04-rerun-after-partial-run/proposal.md)),
and two in the site scripts.

## The sites

- **minimal.opute.io** says "Welcome to Opute, Axiom users!". It runs on guest `minimal-k1` as before.
- **axiom.opute.io** says "Welcome to Axiom!". It runs the same minimal site recipe on its own guest, `axiom-k1`
  (2 GiB), and its own tunnel, `axiom-opute-io`, with a proxied CNAME in the opute.io zone.
- Both pages live in the untracked owner's files `.parity/minimal-site/context/` and `.parity/axiom-site/context/`.
  `site-restore.py` brings both up, and `check_sites` checks that each serves its page.
- [`minimal-site.recipe.yaml`](minimal-site.recipe.yaml) 1.1.1 is the m46 recipe with `axiom` allowed as a hostname
  and the guest's memory as an input (default 4 GiB). The m46 file stays as earlier journeys ran it.

## What was found

1. **The executor (D65).** The first axiom run staged its context, then the agent refused the guest: a second 4 GiB
   guest exceeds the 8 GiB site VM (`host_capacity_saturated`, which is correct). The rerun with a 2 GiB guest failed
   at the guest node's preflight: `resolve get_vm_info argument "uri": resource not found: container:local:axiom-k1`.
   A creating node's preflight runs once the node before it is satisfied, and any error from it failed the node, so a
   recipe that stops part way could not finish without removing what its first run made. The deployment went ahead by
   removing the staged context by hand. 0.7.2 treats admission's "resource not found" refusal of a preflight read as
   an effect not in place, so the node runs its action. Every other preflight error still fails the node.
2. **The site version.** `sitelib` always passed `siteVersion: v1`, and the recipe moves the Service only to a new
   version, so an edited page never reached a VM that already served one. The version is now taken from the page's
   content.
3. **Old versions.** A new version is a new Deployment, and the recipe never removed the one before it. `sitelib` now
   removes every other version's Deployment in the `site` namespace after a run; `site-v1` was removed from
   `minimal-k1`.

## Evidence

- **Unit tests.** `plan::runner::tests::a_preflight_of_an_absent_resource_runs_the_action` and
  `a_preflight_refused_otherwise_fails_the_node`.
- **Repo checks.** `make fuzz`, `rust-check`, `rust-suites`, `e2e-test` and `spec-validate` pass.
- **Gate `e2e-rerun`, run `m49-r1`.** The candidate is `rust-0.7.2-rc1`, built from `9687fe62a`. The journey
  `m49.rerun` ran in 8 min 26 s:
  - The site recipe first ran with guest image `m49-no-such-image`. The run failed with the context applied and the
    guest failed (`Image "m49-no-such-image" not found`); the context stayed staged and no guest existed.
  - e2e-7's own run was the rerun. The context was satisfied, the guest's preflight found no guest and the node
    created it, every later node applied, and the page at `e2e-c12-m49-r1.opute.io` served over verified TLS.
  - The rest of e2e-7 ran: the recipe ran again and found everything in place, a deleted pod came back, and the
    teardown recipe removed the CNAME, the tunnel and the guest.

## Release

0.7.2 was published on 2026-12-05 from `rust-0.7.2-rc1`, unchanged:

- **GitHub.** Release `v0.7.2` targets `9687fe62a` and carries the candidate's 9 files.
- **host-agents.** [#66](https://github.com/wunderous/host-agents/pull/66) pins them in `release/v0.7.2.json`, and
  tag `v0.7.2` on its merge `bc0a83a` published `@opute/host-agent@0.7.2` to npm. The first attempt of publish run
  47488720697 timed out while npm took about 6 minutes to serve the version. The rerun found the published package
  from the same source revision and passed the read-only canary.
- **MCP Registry.** The `mcp-registry` workflow published `v0.7.2`.
- **Site.** [#67](https://github.com/wunderous/host-agents/pull/67) promotes the canary-verified catalog. The site
  image was built from `61ae966`.
- **Site VM.** It was rebuilt on 0.7.2 by `site-restore.py --sha 61ae9661d4973607ddc77801c04140c71bf1e6aa`, which
  brings up minimal.opute.io and axiom.opute.io and passes `check_sites`. The 0.7.1 VM is kept in
  `.parity/retired/site-vm-0.7.1`.

## Upgrade and rollback

0.7.2 reads and writes the same records as 0.7.1, so upgrading needs nothing and rolling back to 0.7.1 is safe. 0.7.1
again fails such a rerun at the preflight.
