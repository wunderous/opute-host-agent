# One name per effect

Status: **decided (owner, 2026-12-03) as D63**: "Write and start and complete that goal" (m47), with every question in
`questions.md` as recommended. Built in m47; see Implementation notes.

## Why

D62 removed the Cloudflare provider's former tool names, after the owner's note of 2026-12-01: "Assume opute has no
user so far besides us so breaking changes that are for the better are fine". The built-in catalog still gives some
effects two names:

- **Tools.** D19, D21 and D22 published 20 built-in host, instance and cluster tools under neutral names, and kept the
  former, vendor-named names as hidden aliases. `tools/call`, plans and provider callbacks still accept them, so a
  caller can reach one effect under two names.
- **Fields.** `install_virtualization_stack` accepts `incusPackage` beside `packageName`, and `provision_container`
  accepts `wslGpuLibs` beside `hostGpuLibs`.
- **Values.** The OCI tools accept `podman`, `buildah` and `buildkit` beside `container-engine`, `image-builder` and
  `build-daemon`. `reconcile_serving_assignment` still publishes `podman` as a `runtime` value, where the OCI tools
  call the same engine `container-engine`.
- **Resource type.** `cloudflared` is a known resource type, while tunnels already have the neutral type `tunnel`. No
  tool binds it, and neither Rust nor Go v0.2.4 ever writes a `cloudflared` URI.

Each spec says removing these is a contract change that needs its own OpenSpec change (owner answer to Q-M36-2).
This is that change.

## What changes

1. **Aliases.** Each former tool name in `catalog/neutral-names.json` is an unknown tool. That holds for `tools/call`,
   for plan nodes, and for a provider's host callback. Each former field is an unknown argument, refused by the
   published input schema. Each former value is outside the published enum and refused. The map stays as the one
   table that turns the recorded definitions' names into published names, but no longer creates aliases.
2. **The serving runtime value.** `reconcile_serving_assignment`'s `runtime` joins the D23 value map, so it publishes
   `container-engine` instead of `podman`. Internally the Consumer still reads `podman`, as the OCI tools do.
3. **Resource type.** `cloudflared` is removed from the known resource types. A URI naming it is refused as an unknown
   type, so tunnels have one type: `tunnel`.
4. **Text.** Error messages that name a former tool, like the shared-host owner check in `install_virtualization_stack`
   and `reset_virtualization_stack`, name the published tool.
5. **Internal callers.** The Cloudflare provider's Kubernetes connector calls `put_cluster_secret` and
   `delete_cluster_resource` instead of their former names.

Everything else is unchanged: published names, schemas apart from the one enum value, effects, admission classes,
defaults and behaviour. That includes host state the OCI domain already keeps with its own values (D23).

## What stays vendor-named, and why (Q3)

A vendor term stays where it names the concrete software the call installs, runs or selects, and no other published
name exists for that effect:
- `ensure_host_tool`'s binary names;
- the local-LLM `runtime` values `ollama` and `llama-cpp`;
- the cluster `source` values `k3s-vm`, `k3s-host` and `k3s-container`;
- the `*_sqlite_database` tools and the `postgres-service` type.

Kubernetes is an open API, not a vendor, and stays. Descriptions keep naming the implementation they drive, such as
Incus, systemd, WSL or cloudflared: that is true, and it creates no second name. A provider's own manifest, binary and
operation descriptions stay too (D14).

## Upgrade and rollback

- **Durable state needs no migration.** No stored record holds a `cloudflared` URI. Plan runs interrupted by a restart
  end as `unknown` and are never resumed, so a stored plan that names a former tool is never executed again. Stored
  rows still show the names that were called.
- **Upgrading.** A 0.6.0 host, or a Go v0.2.4 host (Q4), upgrades by starting 0.7.0 on its state. Existing tunnels,
  units and records are untouched.
- **Rolling back** to 0.6.0 is safe: 0.7.0 writes nothing 0.6.0 cannot read.

## Implementation notes

- **Commits.** `befa735bd` builds `rust-0.7.0-rc2`. It is `53c127410` (rc1, gated on m47-r4) with `pin-project-lite` moved off a yanked version.
- **Gate.** `e2e-one-name` passes on run `m47-r5` (journey `m47.one-name`). The site comes up on 0.6.0, the host is
  upgraded in place to the candidate, and the tunnel still probes routed. Every former name, field and value is
  refused, and the rest of e2e-7 runs on the candidate. See [`evidence/m47/README.md`](../../../../evidence/m47/README.md).
- **Refusing fields.** The published schemas do not set `additionalProperties: false`, so a former field is refused
  by name (`catalog::former_field`) before schema validation, in calls and in plans.
- **An unserved name.** `ensure_local_cluster_runtime`, formerly `ensure_k3d`, is mapped but no build serves
  it.
