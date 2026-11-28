# Describe the mutation gate and the listener without serving modes

Status: **spec text only (m36, 2026-11-28)**. No behavior, default, tool or
setting changes. Settles conflicts between archived deltas, toward what
0.5.6 does.

## Why

Archiving the shipped changes into `openspec/specs/` (m36) put four specs
next to the decisions that superseded their wording:

- `standalone-read-only-gate` (D10, 2026-10-02) keys the read-only gate on
  standalone mode and `OPUTE_STANDALONE_ALLOW_MUTATIONS`, and has a platform
  mode scenario. `platform-neutral-host-agent` (0.4.0) removed both modes,
  and `per-client-mutation-authority` (D55, 0.5.0) says the agent never reads
  that variable and keys the gate on the caller's grant. The D10 error text
  it quotes no longer exists.
- `reject-without-audit-writes` names "the standalone read-only gate" and "a
  running standalone instance".
- `mcp-listener` names "Platform mode's default" bind. The one profile's
  default is `127.0.0.1` (`config::DEFAULT_BIND_HOST`); `0.0.0.0` is an
  operator setting.
- `service-exposure` says "every serving mode" and "a standalone client".

Read together, the tree contradicts itself: one spec requires a setting that
another forbids.

## What Changes

The requirements keep their names, so the committed journeys that cite them
still resolve. So do their scenarios, because OpenSpec matches a MODIFIED
block's scenarios by name; where a name still says platform or standalone
mode, its text says what that mode is now. Their text says what 0.5.6 does:

- The read test is D10's, unchanged: the published effect; for an unpublished
  tool, a declared `read` effect only; a tool the catalog source marks as a
  standalone mutation is never `read` (`catalog::standalone_read_only`).
- The gate applies to a caller whose grant does not include mutations (D55),
  refuses with the `mutation_refused` admission error, and sits after the
  catalog revision check and argument decoding and before lifecycle routing
  (`tools::call`).
- The catalog is the same for every caller.
- The listener and service-domain requirements lose their mode wording.

## Evidence

- `catalog::tests::standalone_read_only_gate`, `tests/mutation_authority.rs`
  (`bearer_is_read_only_without_the_flag`, `read_and_mutate_clients_on_one_agent`,
  `annotations_follow_the_effect`).
- Journeys `e2e1.admission` (gate `e2e-1`) and `mutations.callers` (gate
  `e2e-mutations`), run `m28-r1`.
- `config::tests::one_profile_serves_on_loopback_read_only_by_default`.
- `neutral.profile` (gate `e2e-neutral`): with `OPUTE_AGENT_MODE=platform`
  alone, the agent behaves as a plain start (platform-neutral task 4.2).

## Non-goals

No change to which tools are `read`, to the refusal, to the bind default or
to any schema. The Go-relative evidence requirements in other specs are
an owner question (`evidence/m36/README.md`), not touched here.
