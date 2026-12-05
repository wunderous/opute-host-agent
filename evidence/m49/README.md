# m49: axiom.opute.io, and reruns after a partial run (D65)

On 2026-12-04 the owner asked for minimal.opute.io to welcome Axiom users, then for a page at axiom.opute.io saying
"Welcome to Axiom!", with minimal.opute.io kept as it is. The owner also asked that any gap found in the Host Agent or
the recipe executor during the deployment be addressed, committed, merged and published. One was found in the
executor and recorded as D65 ([`rerun-after-partial-run`](../../openspec/changes/rerun-after-partial-run/proposal.md)),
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
