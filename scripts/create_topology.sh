#!/usr/bin/env bash
set -euo pipefail

# Creates two isolated network namespaces connected via a veth pair:
#   cn-client (10.10.0.1/24, veth-client) <---> cn-server (10.10.0.2/24, veth-server)

# Clean up any stale namespaces/links first so we never layer duplicate interfaces
if ip netns list | grep -qw "cn-client" || ip netns list | grep -qw "cn-server"; then
  echo "Existing namespaces detected; recreating cleanly..."
  sudo ip netns del cn-client 2>/dev/null || true
  sudo ip netns del cn-server 2>/dev/null || true
fi
sudo ip link del veth-client 2>/dev/null || true
sudo ip link del veth-server 2>/dev/null || true

sudo ip netns add cn-client
sudo ip netns add cn-server

sudo ip link add veth-client type veth peer name veth-server

sudo ip link set veth-client netns cn-client
sudo ip link set veth-server netns cn-server

sudo ip -n cn-client addr add 10.10.0.1/24 dev veth-client
sudo ip -n cn-server addr add 10.10.0.2/24 dev veth-server

sudo ip -n cn-client link set lo up
sudo ip -n cn-server link set lo up
sudo ip -n cn-client link set veth-client up
sudo ip -n cn-server link set veth-server up

echo "Verifying connectivity cn-client -> cn-server (10.10.0.2)..."
sudo ip netns exec cn-client ping -c 3 10.10.0.2
echo "Topology ready."
