#!/bin/bash
# D66 check as a fresh user: the packed 0.7.3 launcher with the 0.7.2 release binary,
# under a private HOME and an unused port. Never prints the token.
#   evidence/d66/packed-launcher.sh <launcher .tgz> <host-agent-linux-x64>
set -eo pipefail
TGZ=$(realpath "$1"); BIN=$(realpath "$2")
export HOME=$(mktemp -d) npm_config_cache=$(mktemp -d)
export HOST_MCP_PORT=3214
unset OPUTE_REMOTE_AGENT_ID MCP_AUTH_TOKEN
L() { npx -y --package="$TGZ" opute-host-agent "$@"; }

echo "-- version, no identity"
OPUTE_HOST_AGENT_BINARY=$BIN L version
echo "-- --version, no identity"
OPUTE_HOST_AGENT_BINARY=$BIN L --version
echo "nothing started: daemon state $(test -e $HOME/.cache/opute/host-agent/standalone/daemon.json && echo present || echo absent)"

echo "-- missing binary"
set +e
OPUTE_HOST_AGENT_BINARY=$HOME/no-such-agent L version > $HOME/out 2> $HOME/err; rc=$?
set -e
echo "exit $rc; stdout: $(cat $HOME/out); stderr: $(head -1 $HOME/err)"

echo "-- status with no daemon"
L status || echo "exit $?"

echo "-- background start, status, stop"
export OPUTE_REMOTE_AGENT_ID="local-$(openssl rand -hex 8)" MCP_AUTH_TOKEN="$(openssl rand -hex 32)"
OPUTE_HOST_AGENT_BINARY=$BIN L start --background
L status | python3 -c 'import json,sys; s=json.load(sys.stdin); print({k: s[k] for k in ("running","healthy","launcherVersion","agentVersion")})'
L stop
