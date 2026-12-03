## MODIFIED Requirements

### Requirement: The local-LLM cluster proxy tools are published under cluster names
The Host Agent SHALL publish `ensure_local_llm_cluster_proxy` and
`remove_local_llm_cluster_proxy`. `ensure_local_llm_k3s_proxy` and
`remove_local_llm_k3s_proxy` SHALL be unknown tools (owner decision D63).
The rename SHALL change no field, output key, effect, admission class,
default or behaviour.

#### Scenario: A call by the K3s name
- **WHEN** a client calls `remove_local_llm_k3s_proxy`
- **THEN** the call is answered with JSON-RPC error -32602 `unknown tool`, and `tools/list` shows `remove_local_llm_cluster_proxy`
