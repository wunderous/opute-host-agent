# Owner questions

Each has a recommendation. The owner asked on 2026-12-06 that any gap in the Host Agent be addressed properly in the
Host Agent, following its architecture guide, instead of taking shortcuts. The questions were decided as recommended,
recorded as D67.

### Q1. Which CNAMEs a teardown deletes

- **A (recommended):** only a CNAME that points at the tunnel being removed. A CNAME is a tunnel's when its target is
  `<tunnel id>.cfargotunnel.com`.
- **B:** every CNAME at the hostname, as now. A hostname then cannot move between tunnels without going down, and a
  CNAME a person points elsewhere is deleted by an unrelated teardown.

### Q2. A teardown whose tunnel is already gone

- **A (recommended):** delete a CNAME that points at a tunnel which no longer exists, since nothing else can own it;
  keep one that points at a tunnel that exists or elsewhere.
- **B:** delete nothing. A tunnel deleted outside the provider then leaves its CNAME behind for good.

### Q3. Whether the result says what was kept

- **A (recommended):** no. The result, its fields and its errors stay as they are; a kept CNAME is not an error.
- **B:** a new `keptHostnames` field. That changes the published output schema for a case a caller can read with the
  probe.
