# Provider-neutral tunnel names and a DNS security capability

Status: **decided (owner, 2026-12-01) as D62**: every question in `questions.md` as recommended. Built in m46;
see Implementation notes.

**Amended (owner, 2026-12-01):** "Assume opute has no user so far besides us so breaking changes that are for the
better are fine." So Q1–Q4's aliases are not built: the Cloudflare provider's former names, and the two dead dispatch
names, are removed and answer as unknown tools, and the default activation publishes DNS security beside tunneling
(no opt-in recipe). The design below is kept as decided; where it says alias, the shipped code removes the name. The
K3s local-LLM names stay D19 aliases, since D19's map is how built-in names are renamed; removing D19/D22 aliases is
its own change.

Two parts, released together as 0.6.0:

- **Part A** gives the Cloudflare provider's vendor-named tools, and two built-in K3s tool names, neutral names.
- **Part B** adds `opute.capability.dns-security.v1`: CAA records and DNSSEC, defined without any vendor, with
  Cloudflare as its first provider.

Part B builds on Part A's provider alias mechanism only in that both change the provider manifest model, so they are
designed and reviewed together.

## Why

D14 (`openspec/specs/capability-seam/`) says only a Service Provider names the technology behind a capability. D19 and
D22 applied that to the built-in host, instance and cluster tools.

- **Part A.** The Cloudflare provider's tunneling service declares five vendor-named operations beside the neutral ones
  it already publishes. They are separate operations that reach the same functions, so one effect has up to four
  published names. A second tunneling provider could implement the neutral operations but never
  `ensure_cloudflared_tunnel`, so recipes written against the vendor names can't move providers. Two built-in local-LLM
  tools name K3s where D22 says "cluster". `create_cloudflare_tunnel` and `delete_cloudflare_tunnel` are dispatched but
  in no Service Definition, so never published: dead branches.
- **Part B.** A passive review of opute.io (m44) found no CAA records and DNSSEC off (no DS record). The agent already
  holds a DNS provider's credentials for tunnels, but has no typed way to set either, and a general record-editing
  tool would let any client rewrite a zone's MX or SPF records and take over its mail. Part B adds the two effects
  only, under names any DNS provider can implement (Route 53 is the reference second provider; see Design).

## Part A: neutral tunnel names

### Tunneling: the neutral operations become the only published names

| Published today | Reaches | After |
| --- | --- | --- |
| `ensure_cloudflared_tunnel` | `opute.capability.tunneling.ensure-host-tunnel` | hidden, deprecated alias |
| `get_cloudflare_tunnel_status` | `opute.capability.tunneling.probe-host-tunnel` | hidden, deprecated alias |
| `probe_host_exposure` | `opute.capability.tunneling.probe-host-tunnel` | hidden alias (Q2) |
| `remove_local_llm_cloudflared_tunnel` | `opute.capability.tunneling.remove-host-tunnel` | hidden, deprecated alias |
| `remove_host_exposure` | `opute.capability.tunneling.remove-host-tunnel` | hidden alias (Q2) |
| `install_cloudflared_connector` | `opute.capability.tunneling.install-kubernetes-connector` | hidden, deprecated alias |
| `delete_cloudflared_connector` | `opute.capability.tunneling.delete-kubernetes-connector` | hidden, deprecated alias |
| `create_cloudflare_tunnel`, `delete_cloudflare_tunnel` (unpublished) | the same functions | removed |

The aliases behave as D19's do: `tools/call` accepts each one with its recorded input schema, it reaches the same
Consumer, its operation and audit rows record the name that was called, and it is not listed in `tools/list` or
`get_capability_catalog`.

**Where the alias lives (Q1).** D19's map, `crates/host-agent/catalog/neutral-names.json`, covers only the built-in
catalog. These names belong to a provider's Service Definition, and D14 requires built-in and external capabilities to
follow one architecture. The proposal adds an optional, hidden `aliases` list to an operation in the provider manifest
model: an alias is admitted and audited like its operation, is never listed, and can't collide with a published name
or another provider's alias.

**Schemas.** An alias keeps its recorded input schema. `install_cloudflared_connector` and
`delete_cloudflared_connector` don't require `targetUri` and carry no cluster binding, while the neutral operations
require both. Task 2.4 checks what a call without `targetUri` does today, and the alias keeps exactly that.

### Local LLM: cluster instead of K3s

Through the D19 map, as D22 did for `k8s` (Q3):

| Former name (alias) | Published name |
| --- | --- |
| `ensure_local_llm_k3s_proxy` | `ensure_local_llm_cluster_proxy` |
| `remove_local_llm_k3s_proxy` | `remove_local_llm_cluster_proxy` |

### Found, not changed

The resource type `cloudflared` (`crates/host-agent/src/resource.rs` `KNOWN_TYPES`) names a vendor's connector.
Resource types are part of canonical resource identity and of durable records, so renaming one is a migration of its
own (Q8).

### Consumers moved to the neutral names

- The site recipes: `evidence/m20/minimal-site.recipe.yaml`, `evidence/m20/minimal-site-teardown.recipe.yaml` and
  `evidence/m34/opute-io-site.recipe.yaml`. Each gets a new recipe version.
- The journey generators under `evidence/e2e/journeys/`, for new runs. Committed runs aren't edited.
- The spec text naming the vendor tools: `cloudflare-connector-record`, `cloudflare-tunneling` and
  `cloudflare-null-arguments`, diffed against the current text first (AGENTS.md rule 6).
- wunderous/host-agents: the generated capability pages, and `docs/ddns-vs-cloudflare-tunnel.md`.
- Opute Platform may call the vendor names. The aliases keep it working; removing them is a contract change of its
  own (owner answer to Q-M36-2).

## Part B: the DNS security capability

### Service Definition: `opute.capability.dns-security.v1`

Five operations, named in standard DNS terms (RFC 1034 zones, RFC 8659 CAA, RFC 4034 DS). This text uses short
names; Q9 decides whether they are published as these or as dotted operation IDs like Part A's
(`opute.capability.dns-security.ensure-caa-records`).

| Operation | Effect | Input | Output |
| --- | --- | --- | --- |
| `ensure_dns_caa_records` | mutation | `zone`; optional `name` (a name in the zone, default the apex); `issuers` (1–8 CA domain names, `issue`); optional `wildcardIssuers` (`issuewild`); optional `iodef` (`mailto:` or `https:` URI) | the CAA set now at `name`, and whether it changed |
| `get_dns_caa_records` | read | `zone`; optional `name` | every CAA record at `name`, each marked as set by the agent or not |
| `remove_dns_caa_records` | destructive | `zone`; optional `name` | what was removed |
| `ensure_dnssec` | mutation | `zone` | `status` and `ds` |
| `get_dnssec_status` | read | `zone` | `status` (`off`, `pending` or `active`) and `ds` (key tag, algorithm, digest type, digest) |

Rules every provider follows:

- **One effect each.** The operations write CAA records and the zone's signing setting and nothing else. No
  operation takes a record type, so none can touch A, CNAME, MX or TXT records.
- **What the agent set.** The provider keeps, in its durable state, the CAA set it last wrote at each name.
  `ensure_dns_caa_records` refuses, naming the records it found, when the live CAA set at `name` is neither empty nor
  exactly that set. `remove_dns_caa_records` removes only a set that still matches it. This works on providers with
  no record comments or tags (Route 53).
- **No way to turn signing off.** With a DS record at the registrar, turning signing off makes the zone fail to
  resolve for validating resolvers. That stays a manual step in the provider's console (Q6).
- **The registrar step.** `pending` means the provider signs the zone but the parent has no DS record yet. The output
  carries the DS record for the owner to add at the registrar. A provider that is also the registrar may publish it
  itself and report `active`.
- **Fail closed.** A zone the active provider doesn't serve is refused. A credential without the needed permission is
  refused with the provider's own message naming it. Nothing is changed before every check passes.
- **Inputs a provider needs** (credentials, Route 53's KMS key) come from its activation, never from tool arguments.
- **Resource identity.** A new resource kind `dns-zone`, declared by every operation as the tunneling operations
  declare theirs; the zone is the plain `zone` argument.

One provider owns a capability family at a time (D16, `atomic-provider-publication`), so an agent serves the zones of
its one active DNS security provider. Routing zones to different providers is out of scope.

### First provider: Cloudflare

The Cloudflare provider registers a second service beside tunneling. It uses the same activation and credentials:

- the zone is the one `CLOUDFLARE_ZONE_ID` names; a `zone` argument naming another zone is refused;
- CAA: `/zones/{id}/dns_records` with `type=CAA`;
- DNSSEC: `GET` and `PATCH /zones/{id}/dnssec` (`status: active`), mapped to `off`, `pending` or `active`;
- durable state: `$XDG_STATE_HOME/opute/providers/com.opute.cloudflare/dns-security/`, beside the connector records.

Whether the current token may change DNSSEC is unknown (its permissions are not read). The first live call answers
it; if Cloudflare refuses, the owner adds the permission it names (task 6.2).

### Design check: Route 53 as the reference second provider

Not built here. The definition is checked against it so that nothing depends on Cloudflare:
`ChangeResourceRecordSets`/`ListResourceRecordSets` for CAA; `CreateKeySigningKey` with an asymmetric KMS key from the
provider's activation, `EnableHostedZoneDNSSEC` and `GetDNSSEC` for signing (`NOT_SIGNING` maps to `off`, `SIGNING`
to `pending` or `active`). Route 53 has no record comments, which is why ownership lives in the provider's state.

## Implementation notes (m46)

- **No aliases (owner, 2026-12-01).** The seven former tunneling names are no longer operations of the provider,
  and `create_cloudflare_tunnel` and `delete_cloudflare_tunnel` are no longer dispatched; each is `unknown tool`.
- **Activation.** A provider publishes only the services its activation recipe's `runtime.capabilities` names. The
  default Cloudflare activation, `com.opute.cloudflare.activate-tunneling`, moves to 1.1.0 naming `[tunneling,
  dns-security]`, with the manifest's sha256 pin re-pinned; a caller supplying the 1.0.0 copy is refused by the pin.
  The 1.0.0 file stays in `evidence/e2e/journeys/inputs` as earlier gates ran it.
- **Provider version.** The Cloudflare provider stays 1.0.1, as through every earlier manifest change since its port,
  so every pinned install descriptor keeps working.
- **Committed journeys are frozen.** `verify.py` refuses a gate whose journey file changed after its run, so the
  generators of earlier journeys are not edited; the new journey sets its own probe and activation.
- **One journey, two gates.** `m46.provider` checks both parts in one live run: gates `e2e-neutral-tunnel` and
  `e2e-dns-security` both name it.

## Impact

- **Catalog:** new tools from the Cloudflare provider; Part A's listed names change. The standalone revision is
  re-pinned for the two local-LLM renames, and every revision that includes the Cloudflare provider for both parts, in
  `parity-manifest.json`.
- **Clients** that list tools see neutral names and five new DNS tools. A client or recipe that calls an old name
  is refused as an unknown tool (owner, 2026-12-01).
- **opute.io:** once released, the owner's zone can get CAA records and DNSSEC through the agent (task 6.3). The DS
  record still has to be added at the registrar by hand unless the registrar is Cloudflare.
- **Release:** 0.6.0.
