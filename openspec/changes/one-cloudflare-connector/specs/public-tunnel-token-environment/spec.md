## REMOVED Requirements

### Requirement: The public-MCP connector reads its token from its environment
**Reason**: Decision D57 (owner, 2026-11-28): every connector reads its token with `--token-file`; an environment variable is inherited by child processes and readable from `/proc/<pid>/environ` by the same user.
**Migration**: Replaced by "A Cloudflare connector reads its run token from a private file" and "An env-file public-MCP connector migrates on its next ensure" in `cloudflare-connector-token-file`.
