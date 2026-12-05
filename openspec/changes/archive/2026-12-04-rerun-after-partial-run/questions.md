# Owner questions

Each has a recommendation. The owner asked on 2026-12-04 for any gap found during the axiom.opute.io deployment to be
addressed, committed, merged and published. The questions were decided as recommended, recorded as D65.

### Q1. Which preflight errors mean the effect is not in place

- **A (recommended):** only admission's refusal of a URI no active resource has. That is the one error that says the
  effect is absent rather than that the read could not be made.
- **B:** every preflight error. Then an outage of the read, an authorization or capacity refusal, or a wrong URI would
  run a mutation over an effect that may be in place.

### Q2. Which validations

- **A (recommended):** the preflight of a node with an action. Its job is to decide whether to act.
- **B:** also the validation after an action and validation-only nodes. They wait for an effect that should exist, so
  a missing resource there is a failure to report, not a reason to act.

### Q3. How the runner recognizes the refusal

- **A (recommended):** by admission's structured refusal (`owner: admission`, `code: resource_binding`) and its "resource
  not found" message, with no wire change.
- **B:** a new error code, such as `resource_not_found`. That changes a published error code that clients may match.
