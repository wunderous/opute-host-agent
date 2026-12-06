# cloudflare-tunneling Specification

## Purpose
Route a hostname to a tunnel, and remove a tunnel, without deleting DNS records that are not the tunnel's.

## Requirements

### Requirement: A tunnel's CNAME replaces only address records

When the Cloudflare provider points a hostname at a dedicated tunnel, it SHALL
delete only that hostname's A, AAAA and CNAME records that don't already point
at the tunnel, and SHALL keep every other record at the name. If Cloudflare
refuses the CNAME beside a kept record, the call SHALL fail with that error
and delete nothing else.

#### Scenario: A zone apex with mail records
- **WHEN** `ensure_cloudflared_tunnel` routes the apex, which has an old CNAME, MX records and an SPF TXT record
- **THEN** the old CNAME is replaced by the tunnel's CNAME, and the MX and TXT records stay

#### Scenario: A CNAME already in place
- **WHEN** the hostname's CNAME already points at the tunnel
- **THEN** that record is kept and no new one is created

### Requirement: Removing a tunnel deletes only the CNAMEs that point at it
When the Cloudflare provider removes a dedicated tunnel, it SHALL delete a hostname's CNAME only when the CNAME points
at that tunnel (`<tunnel id>.cfargotunnel.com`), and SHALL keep a CNAME that points at another tunnel or at any other
target (owner decision D67). When the tunnel no longer exists, the provider SHALL delete a CNAME that points at a tunnel
which no longer exists, and SHALL keep every other CNAME. The order of a teardown, the result and the errors SHALL NOT
change.

#### Scenario: A hostname moved to another tunnel
- **WHEN** a hostname's CNAME was moved to tunnel B by B's ensure, and tunnel A, which served it before, is removed
- **THEN** A's connector and tunnel are deleted, the CNAME still points at B, and the hostname still answers through B

#### Scenario: Removing the tunnel the CNAME points at
- **WHEN** the tunnel a hostname's CNAME points at is removed
- **THEN** the CNAME is deleted with the tunnel

#### Scenario: A CNAME that points elsewhere
- **WHEN** a tunnel is removed and one of its hostnames has a CNAME that points at a target other than a tunnel
- **THEN** that CNAME stays
