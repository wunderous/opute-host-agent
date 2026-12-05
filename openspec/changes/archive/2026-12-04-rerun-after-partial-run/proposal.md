# Rerun a recipe after a partial run

Status: **decided (owner, 2026-12-04) as D65**: "In case you identify any gaps in the host agent or the recipe
executor, etc. During the deployment address those and commit and merge and publish once done", with every question
in `questions.md` as recommended. Built in m49; see Implementation notes.

## Why

A plan node with an action first reads its effect (the preflight) unless a node it depends on was applied in the same
run. Until now, any error from that read failed the node. A read of a guest, cluster or service that does not exist
yet is refused by admission ("resource not found"), so the preflight of a node that creates one fails instead of
creating it.

A first run never meets this, because each creating node depends on the node applied just before it, so its action
runs without a preflight. A rerun after a partial run does: the earlier nodes are in place and are satisfied, so the
next node's preflight runs and is refused, and the recipe can never finish without removing what the first run made.

m49 found this while deploying axiom.opute.io with the minimal site recipe: the first run staged the context and then
the guest failed (the agent refused a second 4 GiB guest on the 8 GiB site VM). The rerun with a smaller guest failed
at the guest's preflight, "resolve get_vm_info argument "uri": resource not found: container:local:axiom-k1", and
succeeded only after the staged context was removed by hand.

## What changes

1. **An absent resource is an effect not in place.** When the preflight read of a node with an action is refused by
   admission because no active resource has the URI it names (`resource_binding`, "resource not found"), the node's
   effect is not in place, so its action runs, as after any other failed preflight assertion.
2. **Every other preflight error fails the node, as before**: a URI of another tenant or type, a refusal of the read
   for capacity or authorization, a provider error.
3. **Only the preflight.** The validation after an action, and a validation-only node, keep their behavior.

Nothing else changes: no tool, field, error code, message or durable record.

## Upgrade and rollback

- **Upgrading** from 0.7.1 needs nothing.
- **Rolling back** to 0.7.1 is safe. 0.7.1 again fails such a rerun at the preflight.

## Implementation notes

- **Commit.** `9687fe62a` builds `rust-0.7.2-rc1`.
- **Gate.** `e2e-rerun` passes on run `m49-r1` (journey `m49.rerun`): e2e-7's site recipe first ran with a guest image
  that does not exist and failed at its guest with the context staged; e2e-7's own run then found the context in
  place, created the guest its preflight could not read, applied every later node, and the public site served. See
  [`evidence/m49/README.md`](../../../../evidence/m49/README.md).
- **Code.** `plan::runner::Runner::preflight_node` and `absent_resource`.
