# neutral-provider-tool-names Specification

## Purpose
Publish provider operations under neutral names, with former names as hidden, deprecated aliases (D62).

## Requirements

### Requirement: A provider operation can be a hidden, deprecated alias
A provider manifest operation MAY declare `aliasOf`, naming another
operation of the same service that declares no `aliasOf` and has the same
effect; otherwise the manifest SHALL be refused. An alias SHALL keep its own
input schema, SHALL be admitted, dispatched and audited under the name that
was called, and SHALL NOT appear in `tools/list`, in
`get_capability_catalog` or in the catalog revision.

#### Scenario: An alias of an operation with another effect
- **WHEN** a provider manifest declares a `mutation` operation whose `aliasOf` names a `read` operation
- **THEN** the manifest is refused and the catalog and its revision are unchanged

#### Scenario: A call by an alias
- **WHEN** a client calls a provider alias with arguments its own schema accepts
- **THEN** the call is admitted and executed by the provider as before, and the alias is still absent from `tools/list`

### Requirement: Tunneling operations are published under neutral names only
The Cloudflare provider SHALL publish its tunneling operations only under
the neutral operation names of `opute.capability.tunneling.v1`. The names
`ensure_cloudflared_tunnel`, `get_cloudflare_tunnel_status`,
`probe_host_exposure`, `remove_local_llm_cloudflared_tunnel`,
`remove_host_exposure`, `install_cloudflared_connector` and
`delete_cloudflared_connector` SHALL be hidden, deprecated aliases of the
neutral operation each reaches, with their recorded input schemas. No field,
output key, effect, admission class, resource binding, default or behaviour
SHALL change. Removing the aliases is a contract change and needs its own
OpenSpec change.

#### Scenario: The catalog with the Cloudflare provider active
- **WHEN** a client lists tools while the Cloudflare provider is active
- **THEN** each tunneling effect appears under its neutral operation name and none of the former names appears

#### Scenario: A recipe calls a former name
- **WHEN** a recipe node calls `ensure_cloudflared_tunnel` with its recorded arguments
- **THEN** it behaves exactly as before, and its operation row names `ensure_cloudflared_tunnel`

#### Scenario: An unpublished dispatch name
- **WHEN** a client calls `create_cloudflare_tunnel` or `delete_cloudflare_tunnel`
- **THEN** the call is answered exactly as a call naming a tool that never existed

### Requirement: The local-LLM cluster proxy tools are published under cluster names
The Host Agent SHALL publish `ensure_local_llm_cluster_proxy` and
`remove_local_llm_cluster_proxy`, and SHALL keep `ensure_local_llm_k3s_proxy`
and `remove_local_llm_k3s_proxy` as hidden D19 aliases of them. The rename
SHALL change no field, output key, effect, admission class, default or
behaviour.

#### Scenario: A call by the K3s name
- **WHEN** a client calls `remove_local_llm_k3s_proxy` with its recorded arguments
- **THEN** it behaves exactly as the same call to `remove_local_llm_cluster_proxy`, which is the name `tools/list` shows
