# Restore providers that start after the agent

Status: **decided (owner, 2026-12-03) as D64**: "the provider reconnect fix as m48", with every question in
`questions.md` as recommended. Built in m48; see Implementation notes.

## Why

An agent reconnects each durable active provider generation once, as it starts, before its listener accepts. If a
provider is not answering yet, the agent logs "provider generation restore skipped" and never tries again. The
generation stays active in the store, but none of its tools are published until the agent restarts once more, while
the provider is up.

m47 found this on the dev VM: an upgrade step that started the agent before its providers left the Cloudflare and k3s
tools unpublished (run m47-r2). Every release behaves this way. On a real host the order is not guaranteed: the agent
is a system unit and the providers are user units, so after a reboot, or after the agent restarts while a provider is
down, a host can silently lose its provider tools.

A provider that restarts while the agent runs is not affected: each provider call is its own HTTP request, so calls
fail while the provider is down and succeed once it is back.

## What changes

1. **Late restore.** A durable active generation whose restore fails because its provider is not answering yet (the
   stages `provider_connect` and `manifest_fetch`) is retried in the background. The waits double from 1 s to 30 s,
   and each attempt is bounded by 10 s. Retrying ends when the generation is restored, when it is no longer its
   provider's active generation, or when the agent stops.
2. **Other failures.** A restore that fails at any other stage (a descriptor that does not decode or validate, an
   identity or endpoint mismatch, a mount, registration or persistence error) fails the same way on every attempt.
   It is logged as "provider generation restore skipped", as before, and not retried.
3. **One transition at a time.** Activation and a late restore take one lock, so a late restore never mounts a
   generation an activation has just replaced. Stopping the agent waits for an attempt in progress, then ends the
   retry.
4. **Logs.** The first failed attempt is logged as "provider generation restore pending; retrying until the provider
   answers", with the stage and error. Success is logged as "provider generation restored".
5. **One-shot CLI calls** reconnect once and do not wait for a provider that is down.

Nothing else changes: no tool, field, schema, default or durable record. The first restore still runs before the
listener accepts, so a host whose providers are up starts exactly as before.

## Upgrade and rollback

- **Upgrading** from 0.7.0 needs nothing: the change reads the same durable generations.
- **Rolling back** to 0.7.0 is safe: 0.7.1 writes nothing 0.7.0 cannot read. 0.7.0 again restores only providers
  that answer when it starts.

## Implementation notes

- **Commit.** `33fa7d342` builds `rust-0.7.1-rc1`.
- **Gate.** `e2e-late-provider` passes on run `m48-r1` (journey `m48.late-provider`): with both providers stopped
  the restarted agent served 139 tools and logged 2 pending restores; 4.4 s after the providers started it served
  189, in the same process, and the tunnel made before the restart still probed routed. See
  [`evidence/m48/README.md`](../../../../evidence/m48/README.md).
- **Code.** `provider::runtime::Runtime::retry_restored` and `provider::activation::Activation::reconnect_if_active`.
