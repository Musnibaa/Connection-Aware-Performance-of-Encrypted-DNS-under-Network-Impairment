#!/usr/bin/env bash
set -euo pipefail

sudo ip netns del cn-client 2>/dev/null || true
sudo ip netns del cn-server 2>/dev/null || true
sudo ip link del veth-client 2>/dev/null || true
sudo ip link del veth-server 2>/dev/null || true

echo "Topology destroyed."
