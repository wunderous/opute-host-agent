# m44: security headers on a published service domain (D61)

Goal (2026-11-30): a passive check of www.opute.io found no security headers and an error page naming the web
server's version. The owner reviewed a design for adding the headers through the agent's own publishing tool and asked
for it to be built, committed and published. Change
[`ingress-security-headers`](../../openspec/changes/archive/2026-11-30-ingress-security-headers/proposal.md) records
D61 and adds "A published service domain can carry security headers" to `service-exposure`.

## The design

| Part | Code |
| --- | --- |
| `configure_service_domain` takes `securityHeaders` (`none`, the default, or `baseline`) and `contentSecurityPolicy`. Every refusal comes before anything reaches the cluster: an unknown value, a policy without `baseline`, a policy over 2048 bytes or holding a control character, an ingress class other than `traefik`, and an Ingress name no label can carry. | `clusterops.rs` `security_headers`, `label_value` |
| `baseline` applies one Traefik `Middleware` beside the Ingress. It is labelled `app.kubernetes.io/managed-by: opute-host-agent`, `component: security-headers` and `instance: <ingress>`, and the Ingress references it. It sets HSTS (`max-age=31536000`, forced because Traefik sees plain HTTP behind a tunnel, with no `includeSubDomains` or `preload`), nosniff, `Referrer-Policy: strict-origin-when-cross-origin`, the app's policy with `frame-ancestors 'self'` appended when missing, and removes `Server`. | `headers_middleware`, `headers_middleware_name` |
| A middleware of that name not labelled for this Ingress is refused, never replaced. | `refuse_foreign_middleware` |
| `none` and `remove_service_domain` delete the middleware labelled for that Ingress, by label selector, and nothing else. A cluster without the Traefik CRD has none to delete. | `delete_headers_middleware` |

Seven unit tests in `clusterops::tests` cover these parts with a provider fake that records every operation.

## Runs

The candidate is built locally (`VERSION=0.5.9 make artifacts`) after `make fuzz`; the dev VM is rebuilt from it
(`E2E_VERSION=0.5.9 devvm.py build`), and journey `m44.headers` (`make_headers.py`, probe `headersprobe.py`) runs
e2e-7's public site at `e2e-c8-<run>.opute.io` on the live account with the recipe's domain node asking for
`baseline`.

- **`m44-r1` on `rust-0.5.9-rc1` (`e6cc56083`): finding F1.** With `baseline`, the site answered Traefik's own 404
  (only `nosniff`, Go's `http.NotFound`), from the first recipe run: the router referencing
  `site-e2e-c8-m44-r1.opute.io-security-headers@kubernetescrd` was disabled. Everything else held on the real
  cluster: the foreign middleware and the nginx class were refused with their messages, `none` deleted the
  middleware, and removal left neither object. The probe's Traefik address was also wrong: it took the first address
  Incus lists, which on a K3s node is the flannel interface.
  - **Fix:** the middleware is named after the Ingress with each `.` replaced by `-`. Since two Ingress names can then
    share a middleware name, the ownership check also compares the `instance` label. The probe takes eth0's address.
- **`m44-r2` on `rust-0.5.9-rc2` (`399ca2afc`):** every product check passed. The page answered 200, a visitor's
  fetch carried the four headers, Traefik's response had no `Server`, and Traefik logged no middleware error. Four
  assertions failed on the journey's own mistake: their expected values held `${RUN}`, which the harness expands in
  steps but not in assertions. They now match the hostname by pattern.
- r1 and r2 are retired in `.parity/retired/m44`.
- **Gate run `m44-r3` on `rust-0.5.9-rc2`:** `m44.headers` passes, and `verify.py --gate e2e-headers` passes from the committed receipts.
  - **A visitor's fetch** over verified TLS: `strict-transport-security: max-age=31536000`, `x-content-type-options: nosniff`, `referrer-policy: strict-origin-when-cross-origin`, `content-security-policy: frame-ancestors 'self'` (and `server: cloudflare`, the edge's own).
  - **Traefik's response** carries the same headers and no `Server`; Traefik logs no error naming the middleware.
  - **Refusals:** the foreign middleware and the nginx class were refused with their messages; the foreign middleware kept its header and no label, and neither call applied an Ingress.
  - **`none`:** the agent's middleware was deleted and Traefik's response went back to `server: nginx/1.27.5` with no HSTS. **`baseline` again, then removal:** neither the Ingress nor the middleware was left.
  - The teardown recipe then removed the CNAME, the tunnel and the guest, and no record holds a token.

## Not changed

- **www.opute.io:** its recipe (`evidence/m34/opute-io-site.recipe.yaml`) points the tunnel at the site's Service
  directly, not through an Ingress, so this release changes nothing there. Moving it onto `configure_service_domain`
  with `baseline` is a recipe change of its own; m45 made it ([`evidence/m45`](../m45/README.md)).
- **The site image:** its nginx still names its version on error pages (`server_tokens`). That lives in
  `wunderous/host-agents` `site/nginx.conf`; m45 turned it off.
