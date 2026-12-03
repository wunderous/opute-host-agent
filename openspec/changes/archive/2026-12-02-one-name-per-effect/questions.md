# Owner questions

Each has a recommendation. The owner decided all four as recommended on 2026-12-03 ("Write and start and complete
that goal"), recorded as D63.

### Q1. The D19/D21/D22/D23 aliases

- **A (recommended):** remove every tool, field and value alias. Each former name is an unknown tool, each former
  field an unknown argument, and each former value outside the enum. Keep `neutral-names.json` as the rename table
  the published catalog is built from.
- **B:** keep them hidden and log a deprecation in the audit row.

### Q2. The `cloudflared` resource type

- **A (recommended):** remove it, so tunnels have one type, `tunnel`. Nothing binds or writes `cloudflared`, so no
  stored record needs migrating, and rollback to 0.6.0 is unaffected.
- **B:** rename it to `host-tunnel`. That would add a second tunnel type, again with no producer.

### Q3. The vendor-term sweep

The sweep covered the 139 served tools' names, input fields, enum values and descriptions, error text, and the
resource types.

- **A (recommended):** rename `reconcile_serving_assignment`'s `runtime: podman` to `container-engine` (D23's value),
  and make error text name published tools. Keep:
  - the vendor terms that name the software a call installs or selects (see the proposal);
  - descriptions naming the implementation they drive;
  - provider manifests, binaries and their descriptions.
- **B:** also rename the cluster `source` values (`k3s-vm` to `vm`, and so on) and the local-LLM `runtime` values.
  That hides which software is installed, and gains no second name to remove.

### Q4. The Go v0.2.4 migration source

- **A (recommended):** keep it. It costs nothing to keep, the store's migration tests already cover it, and the
  published v0.2.4 release stays available.
- **B:** drop it, since Opute has no outside users.
