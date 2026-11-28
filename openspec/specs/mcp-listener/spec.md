# mcp-listener Specification

## Purpose
Bind the MCP listener on IPv4 only when it is given the IPv4 wildcard address.

## Requirements

### Requirement: An IPv4 wildcard bind listens on IPv4 only
When `HOST_MCP_BIND_HOST` is `0.0.0.0`, the Host Agent SHALL listen on one
IPv4 socket bound to `0.0.0.0` and SHALL NOT accept IPv6 connections on it.
An empty host or `::` SHALL keep one dual-stack IPv6 socket. The default
bind, `127.0.0.1`, is outside this requirement.

#### Scenario: Platform mode's default bind
- **WHEN** the agent starts with `HOST_MCP_BIND_HOST=0.0.0.0`, the former platform mode's default and now an operator setting, and port 3014
- **THEN** its only listener is IPv4 `0.0.0.0:3014`, and a connection to `[::1]:3014` is refused
