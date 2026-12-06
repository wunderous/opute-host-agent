# Removing a tunnel keeps a CNAME that is not its own

Status: **decided (owner, 2026-12-06) as D67**: "note that if there are any gaps in opute host agent, instead of taking
shortcuts, properly address the gaps in host agent by following its architecture guide", with every question in
`questions.md` as recommended. Built in m51; see Implementation notes.

## Why

Removing a dedicated tunnel (`opute.capability.tunneling.remove-host-tunnel`, and the teardown a connector record
drives) deletes the CNAME at each of its hostnames, whatever that CNAME points at. The connector-record requirement
says a teardown deletes "its CNAMEs and its tunnel", but nothing checked that the CNAME was the tunnel's.

So a hostname cannot move to another tunnel and keep serving. The new tunnel's ensure points the CNAME at itself (the
cloudflare-tunneling requirement replaces a CNAME that does not point at the tunnel). Removing the old tunnel then
deletes that CNAME, and the hostname stops resolving. A CNAME at a hostname that points somewhere other than a tunnel
is deleted too.

m51 found this while moving axiom.opute.io from its own guest's cluster into the cluster that serves minimal.opute.io
and www.opute.io (owner, 2026-12-06). The owner's rule is that the sites are run only through the Host Agent, and that
a gap is fixed in the Host Agent rather than worked around. The only way around it was to remove the old tunnel first
and take the hostname down until the new one was ensured.

## What changes

1. **A teardown deletes a hostname's CNAME only when it points at the tunnel being removed.** A CNAME that points at
   another tunnel, or at any target other than a tunnel, stays.
2. **When the tunnel is already gone,** a CNAME that points at a tunnel which no longer exists is deleted, as a
   leftover of that tunnel. One that points at a tunnel that exists, or elsewhere, stays.
3. **Nothing else changes**: the order of a teardown (connectors, then CNAMEs and tunnel, then the record), the ensure,
   the result, and every tool, field, error code and record.

## Upgrade and rollback

- **Upgrading** from 0.7.2 needs nothing.
- **Rolling back** to 0.7.2 is safe. 0.7.2 again deletes the CNAME of a moved hostname when its old tunnel is removed.

## Implementation notes

- **Code.** `providers::cloudflare::api::unpublish_dedicated_tunnel` and `cname_is_unpublished`.
- **Commit.** `2cb69c7a0` builds `rust-0.7.4-rc1`.
- **Failing first.** Journey `m51.move` on the 0.7.2 agent, run `m51-before`: removing tunnel A deletes the CNAME
  tunnel B had taken, and the site stops answering ("No address associated with hostname").
- **Gate.** `e2e-tunnel-move` passes on run `m51-r1` (journey `m51.move`): e2e-7's public site at
  `e2e-c13-m51-r1.opute.io` moved from tunnel A to tunnel B; removing A deleted A's connector and tunnel and kept the
  record, and the page answered through B; removing B deleted the record; the teardown recipe removed the rest. See
  [`evidence/m51/README.md`](../../../../evidence/m51/README.md).
