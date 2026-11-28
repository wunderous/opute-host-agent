## REMOVED Requirements

### Requirement: Cluster tools follow the neutral name map
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: Replaced by "Cluster tools are published under neutral names", which states the map without Go.

### Requirement: Go names remain accepted until cutover
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: Replaced by "Former cluster tool names remain hidden aliases"; 0.5.6 still accepts them.

### Requirement: The difference stays declared and exact
**Reason**: Decision D27 (owner, 2026-11-04): Go is not the authority and Go-vs-Rust parity is not rerun. The parity evidence that met this requirement stays as the historical record (owner answer to Q-M36-2).
**Migration**: None: the map itself is the requirement.

## ADDED Requirements

### Requirement: Cluster tools are published under neutral names
The Host Agent SHALL publish the cluster tools `get_cluster_resource`,
`delete_cluster_resource`, `get_cluster_resource_status`,
`list_cluster_events`, `put_cluster_secret`, `exec_cluster_command`,
`list_compute_clusters`, `install_cluster_package` and
`render_cluster_package` (owner decision D22, extending D19). Their former
names `get_k8s_resource`, `delete_k8s_resource`, `get_k8s_resource_status`,
`list_k8s_events`, `put_k8s_secret`, `exec_kubernetes_command`,
`list_kubernetes_clusters`, `install_helm_chart` and `render_helm_template`
SHALL NOT be listed. The rename SHALL change no field, output key, effect,
admission class, default or behaviour. `list_clusters`,
`get_cluster_details`, `get_cluster_runtime_details` and
`uninstall_helm_chart` are withdrawn (D37).

#### Scenario: The catalog lists the neutral names
- **WHEN** a client lists tools
- **THEN** each neutral name appears and no former name from this map appears

#### Scenario: Withdrawn tools stay unreachable
- **WHEN** a client calls `list_clusters`, `get_cluster_details`, `get_cluster_runtime_details` or `uninstall_helm_chart`
- **THEN** the call is answered exactly as a call naming a tool that never existed, and none of them is listed

### Requirement: Former cluster tool names remain hidden aliases
`tools/call` SHALL accept each former name in this map as a hidden alias
with its recorded input schema, reaching the same Consumer and recording the
called name. No alias SHALL appear in a published catalog. Removing the aliases is a contract change and needs its own OpenSpec change (owner answer to Q-M36-2).

#### Scenario: A call with a former name
- **WHEN** a client calls `install_helm_chart` with its recorded arguments
- **THEN** it behaves exactly as the same call to `install_cluster_package`
