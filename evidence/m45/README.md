# m45: www.opute.io behind its own security headers

Goal (2026-12-01): the two gaps m44 left on the site (its "Not changed" list). The docs site now gets the D61
baseline headers from the agent that serves it, and its nginx stops naming its version.

| Change | Where |
| --- | --- |
| `server_tokens off`; the generator writes `/.well-known/security.txt` (RFC 9116: Contact is the agent repository's private advisories page, Policy its `SECURITY.md`, Expires 2027-11-30) | wunderous/host-agents#59 (merge `0e07fdf`), site image `sha-0e07fdf…` |
| Docs recipe 1.2.0: one Ingress per hostname (`www.opute.io`, `opute.io`) by `configure_service_domain` with `securityHeaders: baseline`, and the tunnel's target is Traefik. A deploy moves the Ingresses' backend to the new version's Service. | [`evidence/m34/opute-io-site.recipe.yaml`](../m34/opute-io-site.recipe.yaml) |
| `check_sites` requires the four baseline headers on both docs URLs | [`evidence/m35/sitelib.py`](../m35/sitelib.py) |
| The site VM runs the published 0.5.9 files (`.parity/e2e/release/rust-0.5.9-rc2`, SHA256SUMS identical to the v0.5.9 release); 0.5.6 has no `securityHeaders` | `site-restore.py` default `SITE_RELEASE`, `sitelib` default `E2E_VERSION` |

## Run

The 0.5.6 site VM was set aside (`.parity/retired/site-vm-0.5.6`) and `site-restore.py --sha 0e07fdf…` built the
site VM on 0.5.9 and ran both recipes: the minimal site in 374 s, the docs recipe in 39 s (`domain-www`,
`domain-apex`, `tunnel` and `workload` applied). `check_sites` passed: all three URLs 200, the served catalog 0.5.9,
both docs URLs with the headers, the apex mail records unchanged.

From outside, `https://www.opute.io/`, `https://opute.io/` and a 404 under www answer with
`strict-transport-security: max-age=31536000`, `x-content-type-options: nosniff`,
`referrer-policy: strict-origin-when-cross-origin` and `content-security-policy: frame-ancestors 'self'`; the 404
page names `nginx` without a version, and `/.well-known/security.txt` is served.

**Outage:** 02:10:00 to about 02:22 UTC, longer than m35's 5 minutes because two starts failed before the VM came
up. The first build ran without `E2E_VERSION=0.5.9` (devvm.py checks the agent against 0.5.0 by default), and the
second named the site image by a short commit (the image tag needs all 40 characters). `sitelib` now defaults
`E2E_VERSION` to the default release's version, and a short `--sha` is refused before anything stops.

## Not changed

- DNSSEC, CAA and the DMARC report address are Cloudflare settings for the owner.
- The minimal site (`minimal.opute.io`) keeps `securityHeaders` at its default, `none`.
