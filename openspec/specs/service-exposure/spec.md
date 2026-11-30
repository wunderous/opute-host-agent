# service-exposure Specification

## Purpose
Make the published service-domain call usable in every serving configuration.

## Requirements

### Requirement: A published service domain call can succeed
The Host Agent SHALL resolve the target of `configure_service_domain` and
`remove_service_domain` from the inputs their published schema declares.

#### Scenario: Standalone mode maps a hostname
- **WHEN** a client of the one serving profile, which was standalone mode before 0.4.0, calls `configure_service_domain` with every input its listed schema requires
- **THEN** the Ingress is created for the named service, or the call fails with a typed error about those inputs

### Requirement: A published service domain can carry security headers

`configure_service_domain` SHALL accept an optional `securityHeaders` of `none` (the default) or `baseline`, and an
optional `contentSecurityPolicy`, accepted only with `baseline`.

With `baseline`, the Host Agent SHALL publish the Ingress with a Traefik middleware, labelled as the agent's, that adds
the following to every response:
- `Strict-Transport-Security: max-age=31536000`;
- `X-Content-Type-Options: nosniff`;
- `Referrer-Policy: strict-origin-when-cross-origin`;
- a `Content-Security-Policy`: the supplied policy, with `frame-ancestors 'self'` appended when the policy has no
  `frame-ancestors`;

and SHALL remove the `Server` header.

The Host Agent SHALL refuse the call before applying anything when any of these holds:
- `baseline` is requested with an ingress class other than `traefik`;
- a policy is supplied without `baseline`;
- the policy is over 2048 bytes or contains a control character;
- a middleware of that name exists without the agent's label for that Ingress.

With `none`, the Ingress SHALL carry no middleware reference, and the agent's middleware for that Ingress SHALL be
deleted. `remove_service_domain` SHALL delete the agent's middleware for that Ingress, and no other middleware.

#### Scenario: Baseline headers on a published hostname
- **WHEN** a client calls `configure_service_domain` with `securityHeaders` `baseline` for a Service behind Traefik
- **THEN** a response from the hostname carries the five headers and no `Server` header

#### Scenario: Opt-in leaves existing calls unchanged
- **WHEN** a client calls `configure_service_domain` without `securityHeaders`
- **THEN** the Ingress is published as before, with no middleware reference, and no middleware is created

#### Scenario: Unsupported ingress class fails closed
- **WHEN** a client asks for `baseline` with ingress class `nginx`
- **THEN** the call fails with an error naming the class, and nothing is applied

#### Scenario: A foreign middleware is never taken over
- **WHEN** a middleware of the headers name exists without the agent's label for that Ingress, and a client asks for `baseline`
- **THEN** the call fails naming that middleware, and the middleware is unchanged

#### Scenario: Turning the headers off and removing the domain
- **WHEN** a domain published with `baseline` is configured again with `none`, or removed
- **THEN** its labelled middleware is deleted, and responses no longer carry the headers
