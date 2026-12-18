#!/usr/bin/env bash
set -euo pipefail

sudo ip netns exec cn-client tc qdisc del dev veth-client root 2>/dev/null || true
sudo ip netns exec cn-server tc qdisc del dev veth-server root 2>/dev/null || true
echo "Cleared netem qdiscs on veth-client and veth-server."
