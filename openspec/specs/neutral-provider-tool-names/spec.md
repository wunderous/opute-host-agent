# neutral-provider-tool-names Specification

## Purpose
Publish provider operations under neutral names only (D62).

## Requirements

### Requirement: Tunneling operations are published under neutral names only
The Cloudflare provider SHALL publish and dispatch its tunneling operations
only under the neutral operation names of `opute.capability.tunneling.v1`.
The former names `ensure_cloudflared_tunnel`,
`get_cloudflare_tunnel_status`, `probe_host_exposure`,
`remove_local_llm_cloudflared_tunnel`, `remove_host_exposure`,
`install_cloudflared_connector` and `delete_cloudflared_connector`, and the
never-published `create_cloudflare_tunnel` and `delete_cloudflare_tunnel`,
SHALL be unknown tools (owner, 2026-12-01: Opute has no outside users, so
the former names are removed, not aliased). No field, output key, effect,
admission class, resource binding, default or behaviour of a neutral
operation SHALL change.

#### Scenario: The catalog with the Cloudflare provider active
- **WHEN** a client lists tools while the Cloudflare provider is active
- **THEN** each tunneling effect appears under its neutral operation name and none of the former names appears

#### Scenario: A former name
- **WHEN** a client calls `ensure_cloudflared_tunnel`, `create_cloudflare_tunnel` or any other former name
- **THEN** the call is answered with JSON-RPC error -32602 `unknown tool`, exactly as a call naming a tool that never existed

### Requirement: The local-LLM cluster proxy tools are published under cluster names
The Host Agent SHALL publish `ensure_local_llm_cluster_proxy` and
`remove_local_llm_cluster_proxy`, and SHALL keep `ensure_local_llm_k3s_proxy`
and `remove_local_llm_k3s_proxy` as hidden D19 aliases of them. The rename
SHALL change no field, output key, effect, admission class, default or
behaviour.

#### Scenario: A call by the K3s name
- **WHEN** a client calls `remove_local_llm_k3s_proxy` with its recorded arguments
- **THEN** it behaves exactly as the same call to `remove_local_llm_cluster_proxy`, which is the name `tools/list` shows
