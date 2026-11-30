# Security headers on a published service domain

Status: **accepted** (owner decision D61, 2026-11-30: the owner asked to implement the design reviewed that day; its
three open calls were decided as recommended and are recorded below).

## Why

A passive check of www.opute.io on 2026-11-30 found the site sends no security headers: no HSTS,
Content-Security-Policy, X-Content-Type-Options, frame protection or Referrer-Policy, and its error pages name the
web server's version. Any app an assistant publishes through `configure_service_domain` has the same gap unless the app
sets those headers itself. Most don't.

## What Changes

- `configure_service_domain` gains two optional inputs:
  - **`securityHeaders`:** `none` (the default) or `baseline`.
  - **`contentSecurityPolicy`:** a policy string the app supplies. It's accepted only with `baseline`.
- **With `baseline`:** the agent applies one Traefik `Middleware` in the Ingress's namespace, named
  `<ingressName>-security-headers` with each `.` replaced by `-` (Traefik resolves a reference only to a dotless
  name; m44-r1 found a dotted one disables the router). It carries the labels `app.kubernetes.io/managed-by: opute-host-agent`,
  `app.kubernetes.io/component: security-headers` and `app.kubernetes.io/instance: <ingressName>`, and the Ingress references it through
  `traefik.ingress.kubernetes.io/router.middlewares`. Every response then carries:
  - `Strict-Transport-Security: max-age=31536000`, without `includeSubDomains` or `preload`;
  - `X-Content-Type-Options: nosniff`;
  - `Referrer-Policy: strict-origin-when-cross-origin`;
  - `Content-Security-Policy`: the supplied policy, with `frame-ancestors 'self'` appended if the policy has no
    `frame-ancestors`; or just `frame-ancestors 'self'` if no policy is supplied;
  - no `Server` header.
- **Refusals, before anything is applied:**
  - `baseline` with an ingress class other than `traefik`;
  - a policy without `baseline`;
  - a policy over 2048 bytes, or one containing a control character;
  - a `baseline` whose ingress name is too long for a label value (63 characters);
  - a middleware of that name that exists without the agent's label for this Ingress. The agent never takes over a
    middleware it didn't create for it.
- **With `none`:** the Ingress is applied without the reference, and the agent deletes the middleware it labelled for
  that Ingress, if one exists. Calling again with the same inputs changes nothing.
- **`remove_service_domain`:** also deletes the labelled middleware, and only that one.
- **The result:** reports `securityHeaders`, and the middleware's name when there is one.

## Decisions (D61)

1. **Opt-in.** `none` stays the default, so an existing call or recipe behaves exactly as before. A default-on
   profile would change user-visible policy for every existing caller.
2. **HSTS is always part of `baseline`.** If the Cloudflare zone also adds HSTS, the browser uses the first header,
   and both carry a policy the operator chose. The baseline leaves out `includeSubDomains` and `preload`, which can
   lock out other hosts of the zone.
3. **A non-Traefik class is refused.** `baseline` fails closed rather than publishing without the headers it
   promised.

## Impact

- **Catalog:**
  - `configure_service_domain`'s input schema gains two optional properties. No tool is added or removed, and no
    required input changes.
  - Its effect, mutation on the target cluster, is unchanged. No new grant is needed.
- **Wire, durable state, environment:** unchanged.
- **Kubernetes:** the cluster must serve the `middlewares.traefik.io` CRD. K3s's bundled Traefik does.
- **Spec:** `service-exposure` gains "A published service domain can carry security headers".
- **Rollback:** 0.5.8 ignores `securityHeaders`. An Ingress published with `baseline` keeps its middleware until it's
  republished or removed. 0.5.8's `remove_service_domain` deletes the Ingress but leaves the labelled middleware.
- **www.opute.io:** this change doesn't touch it. Its recipe points the tunnel at the site's Service directly, not
  through an Ingress.
